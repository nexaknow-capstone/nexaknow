# Rebuilding NexaKnow

What to do if the EC2 dies, or if you need to set everything up again.

## What survives if the EC2 is lost

| Piece | Where it lives | Lost with the EC2? |
| --- | --- | --- |
| Code, compose, monitoring configs | GitHub (`deploy/`) | No |
| App images | ECR | No |
| Secrets | Parameter Store `/nexaknow/pilot/*` | No |
| IAM roles, SGs, VPC, S3, OIDC | AWS account | No |
| Deploy pipeline | GitHub Actions "Deploy prod" | No |
| Database data | EC2 disk (volume `nexaknow_pgdata`) | **Yes** — restore from backup |
| Grafana dashboards imported by hand | EC2 disk (volume `nexaknow_grafanadata`) | **Yes** — re-import (step 6) |
| Old metrics and logs | EC2 disk | Yes (acceptable) |

## A. Rebuild the EC2 (about 30 minutes)

1. **Launch** — EC2 → Launch instance:
   - Name `nexaknow-ec2`, Ubuntu Server 24.04 LTS, `t3.medium`
   - Key pair: **none** (we use SSM, no SSH)
   - Network: `nexaknow-vpc`, a **public** subnet, auto-assign public IP **on**, security group `nexaknow-sg-ec2`
   - Storage: **30 GB** gp3 (check it really says 30)
   - Advanced details → IAM instance profile: `nexaknow-ec2-role`
   - Advanced details → User data: paste the whole `deploy/bootstrap-ec2.sh`
   - Tags: `Project` = `nexaknow` (deploy and the Grafana tunnel only work on this tag)

2. **Wait ~5 minutes**, then Connect → Session Manager:
```
   sudo su - ubuntu
   tail -3 /var/log/cloud-init-output.log
   docker --version
   docker compose version
   aws --version
   free -h
```
   Expect "NexaKnow bootstrap finished", Docker, compose, AWS CLI v2, and 2 GB swap.

3. **Deploy** — GitHub → Actions → "Deploy prod" → Run workflow → backend tag of a built image (e.g. `94642ce`). Green = app + monitoring running. This also fills `/opt/nexaknow/deploy`.

4. **Check** on the EC2:
```
   cd /opt/nexaknow/deploy
   sudo ./dc.sh ps
   curl -s localhost:8000/health; echo
```

5. **Restore the database** from the latest S3 backup (see the backup runbook, phase G). Skip if starting fresh.

6. **Grafana** — on the Mac, put the new instance ID into the `grafana()` function in `~/.zshrc`, then `source ~/.zshrc`, run `grafana`, open http://localhost:3000 and import dashboards `1860` (Node Exporter Full) and `14282` (cAdvisor).

## B. Starting from an empty AWS account (one-time pieces, in order)

These normally never need redoing. Listed so nothing is forgotten:

1. VPC `nexaknow-vpc` (public + private subnets, no NAT) and security groups `nexaknow-sg-alb`, `nexaknow-sg-ec2` (port 80 only from the ALB SG, no port 22)
2. ECR repos `nexaknow-backend`, `nexaknow-frontend` (tag immutability on)
3. GitHub OIDC provider + role `github-actions-ecr-push` (trust: repo main branch **and** `environment:prod`; policies: ECR push, `deploy-s3-ssm`)
4. EC2 role `nexaknow-ec2-role` (ECR pull, SSM managed instance core, read `/nexaknow/pilot/*`, `s3-deploy-read`)
5. Parameter Store SecureStrings: `db_password`, `clerk_secret_key`, `openai_api_key`, `grafana_admin_password` under `/nexaknow/pilot/`
6. S3 bucket `nexaknow-deploy-663505294237` (private, versioned)
7. GitHub: repo variable `AWS_ACCOUNT_ID`, environment `prod`
8. IAM user `nexaknow-tunnel` (policy `grafana-tunnel-only`) + CLI profile on the Mac
9. Then section A

Known gap: the IAM policy JSONs are not in the repo yet. Planned: move them into code (Terraform, phase J).
