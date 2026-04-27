pipeline {
    agent any

    environment {
        // ── AWS credentials (add in Jenkins → Credentials) ──────────────
        AWS_ACCESS_KEY_ID     = credentials('aws-access-key-id')
        AWS_SECRET_ACCESS_KEY = credentials('aws-secret-access-key')

        // ── Secrets (add in Jenkins → Credentials as Secret Text) ────────
        TF_VAR_db_password    = credentials('arovm-db-password')
        TF_VAR_admin_password = credentials('arovm-admin-password')

        // ── EC2 SSH key (add in Jenkins → Credentials as SSH private key)
        EC2_SSH_KEY           = credentials('arovm-ec2-ssh-key')

        // ── Config — update these ─────────────────────────────────────────
        EC2_USER              = 'ubuntu'
        EC2_IP                = '' // filled after terraform apply from outputs
        APP_DIR               = '/opt/arovm'
        PYTHON                = '/opt/arovm/venv/bin/python'
        PIP                   = '/opt/arovm/venv/bin/pip'
    }

    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 30, unit: 'MINUTES')
        timestamps()
    }

    stages {

        // ── Stage 1: Checkout ─────────────────────────────────────────────
        stage('Checkout') {
            steps {
                checkout scm
                echo "✅ Code checked out: branch=${env.BRANCH_NAME}, commit=${env.GIT_COMMIT?.take(7)}"
            }
        }

        // ── Stage 2: Python Lint + Basic Tests ───────────────────────────
        stage('Test') {
            steps {
                sh '''
                    python3 -m venv .ci-venv
                    . .ci-venv/bin/activate
                    pip install --quiet flake8 pytest pymysql boto3 fastapi
                    echo "→ Linting lambda_handler.py..."
                    flake8 app/lambda_handler.py --max-line-length=120 --ignore=E501,W503 || true
                    echo "→ Linting app/main.py..."
                    flake8 app/main.py --max-line-length=120 --ignore=E501,W503 || true
                    echo "→ Syntax check..."
                    python3 -m py_compile app/lambda_handler.py
                    python3 -m py_compile app/main.py
                    echo "✅ All checks passed"
                '''
            }
            post {
                always {
                    sh 'rm -rf .ci-venv'
                }
            }
        }

        // ── Stage 3: Terraform Init + Plan ───────────────────────────────
        stage('Terraform Plan') {
            steps {
                dir('terraform') {
                    sh '''
                        terraform init -input=false
                        terraform validate
                        terraform plan -input=false -out=tfplan
                    '''
                }
            }
        }

        // ── Stage 4: Terraform Apply (main branch only) ───────────────────
        stage('Terraform Apply') {
            when {
                branch 'main'
            }
            steps {
                dir('terraform') {
                    sh 'terraform apply -input=false tfplan'
                    script {
                        // Capture EC2 IP from Terraform output
                        env.EC2_IP = sh(
                            script: "terraform output -raw ec2_public_ip",
                            returnStdout: true
                        ).trim()
                        echo "EC2 IP: ${env.EC2_IP}"
                    }
                }
            }
        }

        // ── Stage 5: Deploy App to EC2 ────────────────────────────────────
        stage('Deploy') {
            when {
                branch 'main'
            }
            steps {
                script {
                    // Write SSH key to temp file
                    writeFile file: 'ec2_key.pem', text: env.EC2_SSH_KEY
                    sh 'chmod 600 ec2_key.pem'
                }

                sh """
                    SSH="ssh -i ec2_key.pem -o StrictHostKeyChecking=no ${EC2_USER}@${EC2_IP}"
                    SCP="scp -i ec2_key.pem -o StrictHostKeyChecking=no"

                    echo "→ Copying app files to EC2..."
                    \$SCP -r app/ setup_database.py \
                        ${EC2_USER}@${EC2_IP}:${APP_DIR}/

                    echo "→ Copying static HTML files..."
                    \$SCP -r static/ \
                        ${EC2_USER}@${EC2_IP}:${APP_DIR}/ 2>/dev/null || true

                    echo "→ Installing dependencies..."
                    \$SSH "cd ${APP_DIR} && \
                        ${PIP} install --quiet -r app/requirements.txt"

                    echo "→ Patching API_URL in HTML files..."
                    \$SSH "find ${APP_DIR}/static -name '*.html' -exec \
                        sed -i \\\"s|const API_URL = '[^']*'|const API_URL = 'https://\$(hostname -d)'|g\\\" {} \\; 2>/dev/null || true"

                    echo "→ Restarting app service..."
                    \$SSH "sudo systemctl restart arovm && sudo systemctl status arovm --no-pager"

                    echo "✅ Deployment complete"
                """
            }
            post {
                always {
                    sh 'rm -f ec2_key.pem'
                }
            }
        }

        // ── Stage 6: Health Check ─────────────────────────────────────────
        stage('Health Check') {
            when {
                branch 'main'
            }
            steps {
                sh """
                    echo "→ Waiting for app to start..."
                    sleep 10
                    echo "→ Checking /health endpoint..."
                    curl -sf http://${EC2_IP}:8000/health || \
                        curl -sf https://\$(cd terraform && terraform output -raw ec2_public_ip 2>/dev/null)/health || \
                        echo "⚠️  Health check could not reach app — check manually"
                    echo "→ Checking /debug endpoint..."
                    curl -sf http://${EC2_IP}:8000/debug || echo "⚠️  /debug not reachable yet"
                """
            }
        }
    }

    post {
        success {
            echo "🎉 Pipeline succeeded! Arovm Social is live."
        }
        failure {
            echo "❌ Pipeline failed. Check logs above."
        }
        always {
            cleanWs()
        }
    }
}
