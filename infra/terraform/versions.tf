terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # State lives in S3 (Terraform-এর খাতা S3-তে), locked with an S3 lockfile
  backend "s3" {
    bucket       = "nexaknow-tfstate-663505294237"
    key          = "nexaknow/terraform.tfstate"
    region       = "ap-southeast-2"
    encrypt      = true
    use_lockfile = true
  }
}
