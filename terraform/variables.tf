variable "region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "s3_bucket" {
  description = "S3 bucket name for media storage (globally unique)"
  type        = string
  default     = "arovm-social-storage"
}

variable "db_name" {
  description = "MySQL database name"
  type        = string
  default     = "arovm_social_db"
}

variable "db_user" {
  description = "MySQL master username"
  type        = string
  default     = "admin"
}

variable "db_password" {
  description = "RDS MySQL master password (min 8 chars, no /@ characters)"
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.db_password) >= 8
    error_message = "db_password must be at least 8 characters."
  }
}

variable "admin_password" {
  description = "Arovm Social admin account password"
  type        = string
  sensitive   = true
  default     = "Arovm5349"
}

variable "rds_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t3.micro"
}

variable "rds_allocated_storage_gb" {
  description = "RDS allocated storage in GB"
  type        = number
  default     = 20
}

variable "ec2_instance_type" {
  description = "EC2 instance type (t2.micro = free tier)"
  type        = string
  default     = "t2.micro"
}

variable "key_name" {
  description = "EC2 SSH key pair name (must already exist in AWS)"
  type        = string
  default = "project-arovm"
}

variable "domain_name" {
  description = "Your domain name e.g. arovm.com"
  type        = string
  default = "arovmprime.shop"
}

variable "app_port" {
  description = "Port FastAPI/Uvicorn runs on internally"
  type        = number
  default     = 8000
}
