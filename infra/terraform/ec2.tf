# The app server and its daily snapshots
# অ্যাপের সার্ভার আর রোজের snapshot

resource "aws_instance" "app" {
  ami                    = "ami-020728ad6199d7fa0" # Ubuntu image it was built from
  instance_type          = "t3.medium"
  subnet_id              = aws_subnet.public_a.id
  vpc_security_group_ids = [aws_security_group.ec2.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2.name

  # First-boot script: Docker + 2GB swap. Runs only once, at creation.
  # প্রথম চালুর script: শুধু তৈরির সময় একবার চলে
  user_data = file("${path.module}/user-data.sh")

  credit_specification {
    cpu_credits = "unlimited"
  }

  # IMDSv2 only; hop limit 2 so containers (Grafana) can get role credentials
  # IMDSv2 বাধ্যতামূলক; hop 2 যাতে container-ও role-এর চাবি পায়
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size = 30
    volume_type = "gp3"
    # KNOWN GAP: disk is not encrypted. Changing this needs a new disk,
    # so it will be set to true on the next planned rebuild.
    # জানা ফাঁক: disk encrypted না। বদলাতে নতুন disk লাগে, পরের rebuild-এ true হবে
    encrypted = false
  }

  tags = {
    Name    = "Nexaknow-ec2"
    Project = "nexaknow" # deploy (SSM) and snapshots find the server by this tag
  }

  lifecycle {
    # Safety: Terraform refuses to delete this server by mistake
    # নিরাপত্তা: ভুল করে সার্ভার মোছা যাবে না
    prevent_destroy = true
    # A new Ubuntu image or edited first-boot script must NOT rebuild the live server
    # নতুন image বা script বদলালেও চলমান সার্ভার নতুন করে বানাবে না
    ignore_changes = [ami, user_data]
  }
}

# Daily EBS snapshot of every instance tagged Project=nexaknow, keep 7
# Project=nexaknow tag-ওয়ালা সার্ভারের রোজ snapshot, ৭টা রাখে
resource "aws_dlm_lifecycle_policy" "daily" {
  description        = "nexaknow daily snapshot"
  execution_role_arn = "arn:aws:iam::663505294237:role/service-role/AWSDataLifecycleManagerDefaultRole"
  state              = "ENABLED"

  policy_details {
    policy_type    = "EBS_SNAPSHOT_MANAGEMENT"
    resource_types = ["INSTANCE"]
    target_tags    = { Project = "nexaknow" }

    parameters {
      exclude_boot_volume = false
      no_reboot           = false
    }

    schedule {
      name = "Schedule 1"
      variable_tags = {
        instance-id = "$(instance-id)"
        timestamp   = "$(timestamp)"
      }
      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = ["17:00"] # 17:00 UTC = 3-4am Sydney, after the 16:00 DB backup
      }
      retain_rule {
        count = 7
      }
    }
  }
}
