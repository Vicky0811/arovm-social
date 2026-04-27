# Arovm Social – Social Media & Streaming Platform
### AWS Infrastructure | Python FastAPI | Jenkins CI/CD | Terraform IaC

---

## 📌 What Is This Project?

Arovm Social is a full-stack social media and streaming platform — a self-hosted alternative combining features from Instagram, Spotify, and YouTube. Users can upload and stream music and video, post photos and stories, follow creators, like content, manage playlists, receive notifications, and interact with a gossip/chat feed. The platform supports three user roles: regular users, creators (who can upload), and admins (who manage the platform and can broadcast emails).

This repository contains **everything needed to deploy and run AROVM on AWS** — from infrastructure provisioning to CI/CD automation to the application server. Every resource is defined as code, every deployment is automated, and every change to the codebase triggers the full pipeline automatically.

---

## 🏗️ Architecture Overview

```
Developer pushes code to GitHub (main branch)
              │
              ▼
     Jenkins CI/CD Pipeline
     ┌─────────────────────────────────┐
     │  Stage 1: Git Checkout          │
     │  Stage 2: Python Lint + Test    │
     │  Stage 3: Terraform Plan        │
     │  Stage 4: Terraform Apply       │
     │  Stage 5: SSH Deploy to EC2     │
     │  Stage 6: Health Check          │
     └─────────────────────────────────┘
              │
              ▼ (SSH + SCP)
     ┌─────────────────────────────────────────────────────┐
     │               AWS Cloud (us-east-1)                  │
     │                                                       │
     │  ┌─────────────────────────────────────────────┐    │
     │  │              VPC (10.0.0.0/16)               │    │
     │  │                                               │    │
     │  │  Public Subnet (10.0.1.0/24)                 │    │
     │  │  ┌───────────────────────────────────────┐   │    │
     │  │  │  EC2 t2.micro (Ubuntu 22.04)          │   │    │
     │  │  │  ┌─────────────────────────────────┐  │   │    │
     │  │  │  │  Nginx (port 80/443)             │  │   │    │
     │  │  │  │    └── reverse proxy             │  │   │    │
     │  │  │  │  Uvicorn (port 8000)             │  │   │    │
     │  │  │  │    └── FastAPI app               │  │   │    │
     │  │  │  │         └── lambda_handler.py    │  │   │    │
     │  │  │  └─────────────────────────────────┘  │   │    │
     │  │  │  Elastic IP (static public IP)         │   │    │
     │  │  │  SSL via Let's Encrypt / Certbot       │   │    │
     │  │  └───────────────────────────────────────┘   │    │
     │  │                    │  boto3                   │    │
     │  │                    ▼                          │    │
     │  │  ┌─────────────────────────────────────┐     │    │
     │  │  │  S3 Bucket (arovm-social-storage)        │     │    │
     │  │  │  /files  /thumbnails  /avatars      │     │    │
     │  │  │  /stories  /posts  /journals        │     │    │
     │  │  └─────────────────────────────────────┘     │    │
     │  │                                               │    │
     │  │  Private Subnets (10.0.2.0/24, 10.0.3.0/24) │    │
     │  │  ┌───────────────────────────────────────┐   │    │
     │  │  │  RDS MySQL 8.0 (db.t3.micro)          │   │    │
     │  │  │  Not publicly accessible               │   │    │
     │  │  │  EC2 SG → RDS SG (port 3306 only)     │   │    │
     │  │  └───────────────────────────────────────┘   │    │
     │  └─────────────────────────────────────────────┘    │
     └─────────────────────────────────────────────────────┘
```

### Why EC2 over Lambda?

The original backend ran on AWS Lambda + API Gateway. We migrated to EC2 for the following reasons:

| Factor | Lambda | EC2 (current) |
|--------|--------|----------------|
| Cold starts | Yes — added latency on first request | None — always warm |
| Persistent connections | Not supported natively | Full support |
| Streaming (audio/video) | Complicated with API GW limits | Simple via Nginx |
| File upload handling | Size limits, complex setup | Up to 100MB via Nginx |
| Cost at low traffic | Cheaper | ~$8–15/mo (free tier) |
| Debugging | Harder (CloudWatch only) | SSH directly into server |
| Control | Limited | Full OS control |

---

## 📁 Project Structure

```
arovm/
│
├── lambda_handler.py          ← Backend API logic (Python, 1700+ lines, unchanged)
├── setup_database.py          ← One-time MySQL table + admin account setup
├── Jenkinsfile                ← Full 6-stage CI/CD pipeline definition
├── .gitignore                 ← Excludes secrets, state files, build artifacts
│
├── app/
│   ├── main.py                ← FastAPI wrapper — translates HTTP ↔ Lambda events
│   └── requirements.txt       ← Python dependencies (fastapi, uvicorn, pymysql, boto3)
│
├── static/                    ← Frontend HTML files (served via Nginx or directly)
│   ├── index.html             ← Home feed (posts, stories, journals)
│   ├── ArovmMusic.html        ← Music player + local device library
│   ├── ArovmVideo.html        ← Video player
│   ├── ArovmPosts.html        ← Photo/post feed
│   ├── ArovmGossip.html       ← Gossip/chat feed
│   └── profile.html           ← User profile page
│
└── terraform/
    ├── main.tf                ← Provider config + Ubuntu AMI lookup
    ├── variables.tf           ← All input variables with descriptions + defaults
    ├── vpc.tf                 ← VPC, public/private subnets, IGW, route tables, SGs
    ├── ec2.tf                 ← EC2 instance, Elastic IP, IAM role, bootstrap script
    ├── rds.tf                 ← RDS MySQL 8.0, private subnet group
    ├── s3.tf                  ← S3 bucket, public read policy, CORS config
    ├── outputs.tf             ← EC2 IP, DB host, next steps instructions
    └── terraform.tfvars.example  ← Template — copy to terraform.tfvars and fill secrets
```

---

## 🔧 How the App Works

### Backend: lambda_handler.py + FastAPI wrapper

The original backend (`lambda_handler.py`) was written for AWS Lambda. It receives a Lambda event dict and returns a response dict. On EC2, we run it through `app/main.py`, which is a FastAPI application acting as an adapter:

```
Browser HTTP Request
        │
        ▼
   Nginx (port 443)
        │ reverse proxy
        ▼
   Uvicorn (port 8000)
        │
        ▼
   FastAPI app/main.py
        │  translates HTTP request → Lambda event dict
        ▼
   lambda_handler.py  (original, unchanged)
        │  returns Lambda response dict
        ▼
   FastAPI app/main.py
        │  translates response dict → HTTP response
        ▼
   Browser receives JSON response
```

This design means:
- **Zero changes to `lambda_handler.py`** — all 1700+ lines work as-is
- The FastAPI layer is just a thin translation adapter
- If you ever want to go back to Lambda, just remove the wrapper

### EC2 Server Process (systemd)

The app runs as a Linux systemd service called `arovm`. On every deployment Jenkins SSHes into EC2 and runs:

```bash
sudo systemctl restart arovm
```

The service definition (`/etc/systemd/system/arovm.service`) is created by Terraform's `user_data` bootstrap script on first launch. It runs:

```bash
/opt/arovm/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
```

Nginx proxies all traffic from port 80/443 to port 8000 internally.

### SSL / HTTPS

SSL is handled by **Let's Encrypt via Certbot**. Certbot is installed automatically by the Terraform bootstrap script. After your first `terraform apply`, you run Certbot once manually:

```bash
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

Certbot automatically renews the certificate every 90 days via a cron job.

---

## ⚙️ Terraform — What Gets Provisioned

Running `terraform apply` creates the following AWS resources:

| Resource | Details |
|----------|---------|
| VPC | 10.0.0.0/16, DNS hostnames enabled |
| Public Subnet | 10.0.1.0/24 in AZ[0] — EC2 lives here |
| Private Subnet A | 10.0.2.0/24 in AZ[0] — RDS |
| Private Subnet B | 10.0.3.0/24 in AZ[1] — RDS (needs 2 AZs) |
| Internet Gateway | Attached to VPC for public internet access |
| Route Table | Public subnet routes 0.0.0.0/0 → IGW |
| EC2 Security Group | Inbound: 22 (SSH), 80 (HTTP), 443 (HTTPS) |
| RDS Security Group | Inbound: 3306 from EC2 SG only |
| EC2 Instance | t2.micro Ubuntu 22.04, 20GB gp2 EBS |
| Elastic IP | Static public IP attached to EC2 |
| IAM Role | EC2 role with S3Full, SES, CloudWatch access |
| IAM Instance Profile | Attached to EC2 so it can call AWS APIs |
| RDS MySQL 8.0 | db.t3.micro, 20GB, private subnet, not public |
| S3 Bucket | Media storage with public read on /files, /posts etc. |
| S3 CORS Config | Allows browser audio/video streaming and uploads |

The bootstrap `user_data` script inside `ec2.tf` automatically:
- Updates Ubuntu packages
- Installs Python 3.11, pip, venv
- Installs Nginx and Certbot
- Installs Git
- Creates `/opt/arovm/` app directory and Python virtualenv
- Installs all Python dependencies
- Writes `/opt/arovm/.env` with DB and S3 environment variables
- Creates the `arovm` systemd service
- Configures Nginx as a reverse proxy for the app

---

## 🚀 Deployment Guide

### Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Terraform | ≥ 1.6 | Infrastructure provisioning |
| AWS CLI | any | Authentication |
| Python 3 + pip | ≥ 3.9 | CI lint/test stage |
| Git | any | Source control |

Your AWS IAM user needs: EC2, RDS, S3, IAM, VPC, SES permissions (or AdministratorAccess for simplicity).

---

### Step 1 — Create EC2 Key Pair

This is needed for Jenkins to SSH into EC2 for deployments.

```bash
aws ec2 create-key-pair \
  --key-name arovm-key \
  --query 'KeyMaterial' \
  --output text > arovm-key.pem

chmod 400 arovm-key.pem
```

Keep `arovm-key.pem` safe. You will add it to Jenkins credentials.

---

### Step 2 — Configure Terraform Variables

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars`:

```hcl
region         = "us-east-1"
s3_bucket      = "arovm-social-storage"        # must be globally unique
db_name        = "arovm_social_db"
db_user        = "admin"
db_password    = "YourStrongPassword123!" # min 8 chars, no / @ "
admin_password = "YourAdminPassword!"
ec2_instance_type = "t2.micro"            # free tier eligible
key_name       = "arovm-key"              # must match your key pair name in AWS
domain_name    = "yourdomain.com"         # your actual domain
```

⚠️ Never commit `terraform.tfvars` to Git — it contains your secrets. It is in `.gitignore`.

---

### Step 3 — Terraform Init and Apply

```bash
cd terraform
terraform init      # downloads AWS provider
terraform plan      # preview what will be created (nothing created yet)
terraform apply     # creates all AWS resources (~10-15 min due to RDS)
```

Type `yes` when prompted. At the end, Terraform prints:

```
ec2_public_ip = "3.x.x.x"
db_host       = "arovm-social-db.xxxxxxxxxx.us-east-1.rds.amazonaws.com"
s3_bucket     = "arovm-social-storage"
```

---

### Step 4 — Point Your Domain DNS

In your domain registrar (GoDaddy, Namecheap, Route53, etc.), add:

```
A record:    yourdomain.com      →  <EC2 Elastic IP>
A record:    www.yourdomain.com  →  <EC2 Elastic IP>
```

DNS propagation takes 5–30 minutes.

---

### Step 5 — Enable SSL (Run Once on EC2)

```bash
ssh -i arovm-key.pem ubuntu@<EC2-IP>

sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
# Follow prompts — enter email, agree to terms
# Certbot automatically updates Nginx config for HTTPS
```

---

### Step 6 — Setup Database (Run Once on EC2)

```bash
ssh -i arovm-key.pem ubuntu@<EC2-IP>

cd /opt/arovm
source venv/bin/activate

export DB_HOST="arovm-social-db.xxxxxxxxxx.us-east-1.rds.amazonaws.com"
export DB_PASSWORD="YourStrongPassword123!"
export ADMIN_PASSWORD="YourAdminPassword!"

python setup_database.py
# Creates all tables + admin account
# Takes ~10 seconds
```

---

### Step 7 — Deploy App (First Time)

```bash
# From your local machine
scp -i arovm-key.pem -r lambda_handler.py setup_database.py app/ \
    ubuntu@<EC2-IP>:/opt/arovm/

ssh -i arovm-key.pem ubuntu@<EC2-IP>
cd /opt/arovm
pip install -r app/requirements.txt
sudo systemctl start arovm
sudo systemctl status arovm
```

---

### Step 8 — Verify

```bash
curl https://yourdomain.com/health
# Expected: {"status": "ok", "service": "arovm-social"}

curl https://yourdomain.com/debug
# Expected: {"db": "ok", "file_count": 0, "bucket": "arovm-social-storage"}
```

---

## 🔁 Jenkins CI/CD Pipeline

After the one-time setup above, all future deployments are fully automated via Jenkins.

### Jenkins Credentials to Add

Go to **Manage Jenkins → Credentials → Global → Add Credential**:

| Credential ID | Type | Value |
|--------------|------|-------|
| `aws-access-key-id` | Secret text | Your AWS Access Key ID |
| `aws-secret-access-key` | Secret text | Your AWS Secret Access Key |
| `arovm-db-password` | Secret text | RDS password |
| `arovm-admin-password` | Secret text | Admin account password |
| `arovm-ec2-ssh-key` | SSH Username with private key | Contents of arovm-key.pem |

### Jenkins Tools to Configure

Go to **Manage Jenkins → Global Tool Configuration**:
- **JDK**: Not needed (Python project)
- **Terraform**: Install latest stable
- **Python**: Available on agent (install via apt if needed)

### Create the Jenkins Pipeline Job

1. **New Item** → name it `arovm-pipeline` → select **Pipeline**
2. Under Pipeline section:
   - Definition: **Pipeline script from SCM**
   - SCM: **Git**
   - Repository URL: your GitHub/GitLab repo URL
   - Branch: `*/main`
   - Script Path: `Jenkinsfile`
3. **Save** → **Build Now** for first run

### Pipeline Stages Explained

```
Stage 1 — Checkout
  Git pulls the latest code from your repository.
  Logs the branch name and commit hash for traceability.

Stage 2 — Test
  Creates a temporary Python virtualenv (.ci-venv).
  Runs flake8 linting on lambda_handler.py and app/main.py.
  Runs py_compile syntax check on both files.
  Destroys the virtualenv after — no leftover artifacts.

Stage 3 — Terraform Plan
  Runs terraform init to ensure providers are downloaded.
  Runs terraform validate to check HCL syntax.
  Runs terraform plan and saves output to tfplan file.
  At this stage nothing in AWS is touched yet.

Stage 4 — Terraform Apply  (main branch only)
  Applies the saved tfplan to AWS.
  If infrastructure already exists, only changed resources are updated.
  Captures the EC2 public IP from terraform output for use in next stage.
  Skipped on feature branches — safe to plan without applying.

Stage 5 — Deploy
  Writes the SSH private key to a temp file (ec2_key.pem).
  SCPs app files to EC2: lambda_handler.py, app/, static HTML files.
  SSHs into EC2 and runs pip install to update dependencies.
  Restarts the arovm systemd service to load new code.
  Deletes the temp key file immediately after use.

Stage 6 — Health Check
  Waits 10 seconds for the service to fully start.
  Hits /health endpoint to confirm FastAPI is running.
  Hits /debug endpoint to confirm DB connection is working.
  Reports success or warns if not reachable.
```

### What Triggers a Build?

- **Manual:** Click "Build Now" in Jenkins
- **On push (recommended):** Add a GitHub Webhook:
  - GitHub repo → Settings → Webhooks → Add webhook
  - Payload URL: `http://your-jenkins-server:8080/github-webhook/`
  - Content type: `application/json`
  - Trigger: **Just the push event**

---

## 📡 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | FastAPI health check |
| GET | `/debug` | DB connection + S3 bucket status |
| POST | `/auth/register` | Create new account |
| POST | `/auth/login` | Login, returns session token |
| GET | `/files?filter=audio` | List music files |
| POST | `/files/upload` | Get presigned S3 URL for upload |
| POST | `/files/:id/like` | Like a file |
| GET | `/artists` | List artist profiles |
| GET | `/albums` | List albums |
| POST | `/albums` | Create album |
| POST | `/albums/:id/add` | Add file to album |
| GET | `/playlists` | List playlists |
| POST | `/playlists` | Create playlist |
| GET | `/recommendations` | Get personalized recommendations |
| POST | `/subscribe` | Subscribe to a creator |
| GET | `/notifications` | Get user notifications |
| POST | `/broadcast` | Admin: broadcast email to all users |

Full route list: see `lambda_handler.py` — every route is clearly labelled.

---

## 👤 User Roles

| Role | Permissions |
|------|-------------|
| `user` | Browse, like, comment, subscribe, stream |
| `creator` | All user permissions + upload music/video/posts/stories |
| `admin` | All creator permissions + dashboard, delete any content, broadcast emails |

Default admin: `admin@arovm.com` — password set via `ADMIN_PASSWORD` env var.

---

## 💰 Cost Estimate (us-east-1)

| Service | Spec | Monthly Cost |
|---------|------|-------------|
| EC2 | t2.micro, 20GB gp2 (free tier 12 months) | $0 → $8.50 |
| RDS MySQL | db.t3.micro, 20GB gp2 | ~$15 |
| S3 | 10GB storage + transfers | ~$0.25 |
| Elastic IP | Attached to running instance | $0 |
| Data Transfer | Moderate streaming traffic | ~$1–3 |
| **Total** | | **~$15–27/mo** |

### Cost Optimization Applied
- EC2 t2.micro free tier (first 12 months free)
- RDS single-AZ (no multi-AZ cost)
- S3 lifecycle policies for old media
- CloudWatch alarms for cost spike alerts
- Right-sized instances based on actual traffic

---

## 🔄 Common Operations

### Redeploy after code change
```bash
git push origin main
# Jenkins picks it up automatically via webhook
```

### Restart app manually on EC2
```bash
ssh -i arovm-key.pem ubuntu@<EC2-IP>
sudo systemctl restart arovm
sudo systemctl status arovm
```

### View app logs
```bash
ssh -i arovm-key.pem ubuntu@<EC2-IP>
journalctl -u arovm -f        # live logs
journalctl -u arovm -n 100    # last 100 lines
```

### View Nginx logs
```bash
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### SSH into EC2
```bash
ssh -i arovm-key.pem ubuntu@<EC2-IP>
```

### Destroy all infrastructure
```bash
cd terraform
terraform destroy
```
> ⚠️ S3 bucket has `force_destroy = false`. Empty it manually first, or change to `true` in `s3.tf` before destroying.

---

## 🐛 Troubleshooting

| Problem | Check |
|---------|-------|
| App not starting | `journalctl -u arovm -n 50` |
| 502 Bad Gateway | Uvicorn not running — `systemctl status arovm` |
| DB connection failed | Check `.env` file DB_HOST matches RDS endpoint |
| SSL not working | Run certbot again: `sudo certbot --nginx -d yourdomain.com` |
| Jenkins deploy fails | Check EC2_IP is set in Jenkinsfile environment |
| S3 upload failing | Check EC2 IAM role has S3FullAccess |
| Terraform state error | Never run terraform from two places simultaneously |

---

## 🔐 Security Notes

- RDS is in **private subnets** — not reachable from internet, only from EC2
- EC2 security group allows SSH (port 22) from anywhere — restrict to your IP in production
- Secrets are passed via environment variables, never hardcoded
- `.gitignore` excludes `terraform.tfvars`, `.pem` files, and `.env`
- SSL enforced via Nginx redirect: HTTP → HTTPS
- S3 public read restricted to `/files`, `/posts`, `/avatars` etc. — not entire bucket

---

## 📞 Support

- **GitHub:** [github.com/Vicky0811](https://github.com/Vicky0811/)
- **LinkedIn:** [linkedin.com/in/vicky-kumar-a0056617b](https://linkedin.com/in/vicky-kumar-a0056617b)
- **Email:** vickykumar16590@gmail.com
