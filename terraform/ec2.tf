# ─────────────────────────────────────────────
# Elastic IP — static public IP for your domain DNS
# ─────────────────────────────────────────────
resource "aws_eip" "app" {
  domain   = "vpc"
  instance = aws_instance.app.id
  tags     = { Name = "${local.prefix}-eip" }
}

# ─────────────────────────────────────────────
# IAM Role for EC2 (S3 + CloudWatch access)
# ─────────────────────────────────────────────
resource "aws_iam_role" "ec2" {
  name = "${local.prefix}-ec2-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ec2_s3" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonS3FullAccess"
}

resource "aws_iam_role_policy_attachment" "ec2_ses" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSESFullAccess"
}

resource "aws_iam_role_policy_attachment" "ec2_cloudwatch" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchLogsFullAccess"
}

resource "aws_iam_instance_profile" "ec2" {
  name = "${local.prefix}-ec2-profile"
  role = aws_iam_role.ec2.name
}

# ─────────────────────────────────────────────
# EC2 Instance — t2.micro (free tier)
# ─────────────────────────────────────────────
resource "aws_instance" "app" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.ec2_instance_type
  subnet_id              = aws_subnet.public_a.id
  vpc_security_group_ids = [aws_security_group.ec2.id]
  key_name               = var.key_name
  iam_instance_profile   = aws_iam_instance_profile.ec2.name

  root_block_device {
    volume_size = 20    # GB — free tier allows up to 30
    volume_type = "gp2"
  }

  user_data = <<-EOF
    #!/bin/bash
    set -e

    # ── System update ──────────────────────────────────────
    apt-get update -y
    apt-get upgrade -y

    # ── Python 3.11 + pip ──────────────────────────────────
    apt-get install -y python3.11 python3.11-venv python3-pip

    # ── Nginx ──────────────────────────────────────────────
    apt-get install -y nginx

    # ── Certbot for SSL (Let's Encrypt) ───────────────────
    apt-get install -y certbot python3-certbot-nginx

    # ── Git ────────────────────────────────────────────────
    apt-get install -y git

    # ── App directory ──────────────────────────────────────
    mkdir -p /opt/arovm
    python3.11 -m venv /opt/arovm/venv
    /opt/arovm/venv/bin/pip install --upgrade pip
    /opt/arovm/venv/bin/pip install fastapi uvicorn[standard] pymysql boto3 python-multipart

    # ── Environment variables ──────────────────────────────
    cat > /opt/arovm/.env <<ENVFILE
    DB_HOST=${aws_db_instance.mysql.address}
    DB_NAME=${var.db_name}
    DB_USER=${var.db_user}
    DB_PASSWORD=${var.db_password}
    DB_PASS=${var.db_password}
    S3_BUCKET=${var.s3_bucket}
    REGION=${var.region}
    ADMIN_PASSWORD=${var.admin_password}
    ENVFILE

    # ── Systemd service ────────────────────────────────────
    cat > /etc/systemd/system/arovm.service <<SERVICE
    [Unit]
    Description=Arovm Social FastAPI App
    After=network.target

    [Service]
    User=ubuntu
    WorkingDirectory=/opt/arovm
    EnvironmentFile=/opt/arovm/.env
    ExecStart=/opt/arovm/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${var.app_port} --workers 2
    Restart=always
    RestartSec=5

    [Install]
    WantedBy=multi-user.target
    SERVICE

    systemctl daemon-reload
    systemctl enable arovm

    # ── Nginx config ───────────────────────────────────────
    cat > /etc/nginx/sites-available/arovm <<NGINX
    server {
        listen 80;
        server_name ${var.domain_name} www.${var.domain_name};

        client_max_body_size 100M;

        location / {
            proxy_pass         http://127.0.0.1:${var.app_port};
            proxy_set_header   Host \$host;
            proxy_set_header   X-Real-IP \$remote_addr;
            proxy_set_header   X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header   X-Forwarded-Proto \$scheme;
            proxy_read_timeout 300s;
        }
    }
    NGINX

    ln -sf /etc/nginx/sites-available/arovm /etc/nginx/sites-enabled/arovm
    rm -f /etc/nginx/sites-enabled/default
    nginx -t && systemctl reload nginx

    echo "Bootstrap complete. Deploy app code and run: sudo systemctl start arovm"
  EOF

  tags = { Name = "${local.prefix}-app-server" }
}
