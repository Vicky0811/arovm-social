resource "aws_s3_bucket" "media" {
  bucket        = var.s3_bucket
  force_destroy = false # safety: don't wipe media on terraform destroy
  tags          = { Name = var.s3_bucket }
}

# Must disable before the bucket policy can grant public read
resource "aws_s3_bucket_public_access_block" "media" {
  bucket                  = aws_s3_bucket.media.id
  block_public_acls       = false
  ignore_public_acls      = false
  block_public_policy     = false
  restrict_public_buckets = false
}

# Public read on specific media prefixes only — not the entire bucket
resource "aws_s3_bucket_policy" "public_read" {
  bucket     = aws_s3_bucket.media.id
  depends_on = [aws_s3_bucket_public_access_block.media]

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "PublicReadMedia"
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource = [
        "${aws_s3_bucket.media.arn}/files/*",
        "${aws_s3_bucket.media.arn}/thumbnails/*",
        "${aws_s3_bucket.media.arn}/avatars/*",
        "${aws_s3_bucket.media.arn}/artist-avatars/*",
        "${aws_s3_bucket.media.arn}/stories/*",
        "${aws_s3_bucket.media.arn}/posts/*",
        "${aws_s3_bucket.media.arn}/journal-resources/*",
      ]
    }]
  })
}

# Required so browsers can stream audio/video and upload files directly
resource "aws_s3_bucket_cors_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  cors_rule {
    allowed_headers = ["*"]
    allowed_methods = ["GET", "PUT", "POST", "HEAD", "DELETE"]
    allowed_origins = ["*"]
    expose_headers  = ["ETag", "Content-Length", "Content-Range", "Content-Type", "Accept-Ranges"]
    max_age_seconds = 3600
  }
}
