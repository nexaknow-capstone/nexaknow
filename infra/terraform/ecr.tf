# Container image repositories (image-এর গুদাম). Tags cannot be overwritten (IMMUTABLE).
resource "aws_ecr_repository" "backend" {
  name                 = "nexaknow-backend"
  image_tag_mutability = "IMMUTABLE"

  encryption_configuration {
    encryption_type = "AES256"
  }
  image_scanning_configuration {
    scan_on_push = false # Trivy in CI is the real gate
  }
}

resource "aws_ecr_repository" "frontend" {
  name                 = "nexaknow-frontend"
  image_tag_mutability = "IMMUTABLE"

  encryption_configuration {
    encryption_type = "AES256"
  }
  image_scanning_configuration {
    scan_on_push = false
  }
}

# Keep the last 10 images in each repo, delete older ones (শেষ ১০টা রাখো)
locals {
  ecr_keep_last_10 = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "keep last 10"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}

resource "aws_ecr_lifecycle_policy" "backend" {
  repository = aws_ecr_repository.backend.name
  policy     = local.ecr_keep_last_10
}

resource "aws_ecr_lifecycle_policy" "frontend" {
  repository = aws_ecr_repository.frontend.name
  policy     = local.ecr_keep_last_10
}

# Already exist in AWS: adopt them (আগে থেকেই আছে, খাতায় তোলো)
import {
  to = aws_ecr_repository.backend
  id = "nexaknow-backend"
}
import {
  to = aws_ecr_repository.frontend
  id = "nexaknow-frontend"
}
import {
  to = aws_ecr_lifecycle_policy.backend
  id = "nexaknow-backend"
}
import {
  to = aws_ecr_lifecycle_policy.frontend
  id = "nexaknow-frontend"
}
