output "ec2_public_ip" {
  description = "EC2 Elastic IP — point your domain A record here"
  value       = aws_eip.app.public_ip
}

output "db_host" {
  description = "RDS MySQL hostname — export as DB_HOST before running setup_database.py"
  value       = aws_db_instance.mysql.address
}

output "s3_bucket" {
  description = "S3 media bucket name"
  value       = aws_s3_bucket.media.id
}

output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "next_steps" {
  description = "Instructions to complete setup after terraform apply"
  value       = <<-EOT

    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    ✅  TERRAFORM APPLY COMPLETE — Arovm Social
    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    EC2 IP    : ${aws_eip.app.public_ip}
    DB Host   : ${aws_db_instance.mysql.address}
    S3 Bucket : ${aws_s3_bucket.media.id}

    ── Step 1: Point DNS ───────────────────────────────────
    Add A record: yourdomain.com → ${aws_eip.app.public_ip}

    ── Step 2: SSH into EC2 ────────────────────────────────
    ssh -i arovm-social-key.pem ubuntu@${aws_eip.app.public_ip}

    ── Step 3: Enable SSL (run once) ───────────────────────
    sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

    ── Step 4: Setup database (run once) ───────────────────
    cd /opt/arovm
    source venv/bin/activate
    export DB_HOST="${aws_db_instance.mysql.address}"
    export DB_PASSWORD="<your db_password>"
    export ADMIN_PASSWORD="<your admin_password>"
    python setup_database.py

    ── Step 5: Verify ──────────────────────────────────────
    curl http://${aws_eip.app.public_ip}:8000/health
    # Expected: {"status":"ok","service":"arovm-social"}

    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  EOT
}
