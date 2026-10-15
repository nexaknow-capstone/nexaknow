provider "aws" {
  region = "ap-southeast-2"

  # Safety lock: refuse to run against any other AWS account
  # (অন্য account-এর চাবি পেলে Terraform শুরুতেই থেমে যাবে)
  allowed_account_ids = ["663505294237"]
}
