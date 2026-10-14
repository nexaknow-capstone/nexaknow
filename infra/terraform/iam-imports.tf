# Already exist in AWS: adopt them (আগে থেকেই আছে, খাতায় তোলো)

# GitHub Actions -> AWS (OIDC), used by CI and Deploy prod
import {
  to = aws_iam_openid_connect_provider.github
  id = "arn:aws:iam::663505294237:oidc-provider/token.actions.githubusercontent.com"
}
import {
  to = aws_iam_role.github_actions
  id = "github-actions-ecr-push"
}
import {
  to = aws_iam_role_policy.github_ecr_push
  id = "github-actions-ecr-push:ecr-push-policy"
}
import {
  to = aws_iam_role_policy.github_deploy
  id = "github-actions-ecr-push:deploy-s3-ssm"
}

# The EC2's badge
import {
  to = aws_iam_role.ec2
  id = "nexaknow-ec2-role"
}
import {
  to = aws_iam_instance_profile.ec2
  id = "nexaknow-ec2-role"
}
import {
  to = aws_iam_role_policy_attachment.ec2_ssm
  id = "nexaknow-ec2-role/arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
import {
  to = aws_iam_role_policy_attachment.ec2_ecr_read
  id = "nexaknow-ec2-role/arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}
import {
  to = aws_iam_role_policy.ec2_params_s3
  id = "nexaknow-ec2-role:nexaknow-ec2-params-s3"
}
import {
  to = aws_iam_role_policy.ec2_backup_write
  id = "nexaknow-ec2-role:s3-backup-write"
}
import {
  to = aws_iam_role_policy.ec2_deploy_read
  id = "nexaknow-ec2-role:s3-deploy-read"
}
import {
  to = aws_iam_role_policy.ec2_sns_publish
  id = "nexaknow-ec2-role:sns-alerts-publish"
}

# Grafana tunnel user (Mac -> EC2 port forwarding only)
import {
  to = aws_iam_user.tunnel
  id = "nexaknow-tunnel"
}
import {
  to = aws_iam_user_policy.tunnel
  id = "nexaknow-tunnel:grafana-tunnel-only"
}
