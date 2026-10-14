# NexaKnow — Terraform খাতা (১৩–১৪ অক্টোবর ২০২৬)

আজ কী করেছি, কোন command কেন, আর কী বাকি। কোড/command ইংরেজিতে, ব্যাখ্যা বাংলায়।

---

## ০. আগে বোঝার জিনিস

| জিনিস | মানে |
|---|---|
| **কোড** (`*.tf`) | AWS-এ কী কী থাকা উচিত, কেমন হওয়া উচিত — repo-র `infra/terraform/` ফোল্ডারে |
| **খাতা** (state) | Terraform-এর হিসাব: কোন কোড = AWS-এর কোন আসল জিনিস। S3 bucket `nexaknow-tfstate-663505294237`-এ |
| **import** | AWS-এ আগে থেকে থাকা জিনিস Terraform-কে "চিনিয়ে" দেওয়া, নতুন না বানিয়ে |
| **plan** | কোড আর বাস্তব মিলিয়ে দেখা — কী বদলাবে। **কিছু বদলায় না** |
| **apply** | plan-এ যা দেখিয়েছে তা সত্যিই করা |

Terraform চলে **Mac-এ**, EC2-তে না। প্রতিটা session-এর শুরুতে:

```bash
cd /Users/fahim/Documents/nexaknow/infra/terraform
export AWS_PROFILE=nexaknow-tf
aws sts get-caller-identity --query Account --output text   # 663505294237 চাই
```

কেন `AWS_PROFILE`: Mac-এর default profile অন্য একটা account-এ (013929207276) পয়েন্ট করে। ভুল account-এ কাজ হওয়া ঠেকাতে। `providers.tf`-এ `allowed_account_ids` দিয়ে দ্বিতীয় তালা।

---

## ১. Pattern Sheet — যেকোনো AWS জিনিস কোডে আনা

```
১. খোঁজো      ID কী  (aws <service> describe-... / list-...)
২. চিরকুট     import { to = aws_<type>.<name>  id = "<ID>" }
৩. খসড়া      terraform plan -generate-config-out=X-generated.tf
৪. পরিষ্কার   অপ্রয়োজনীয় লাইন বাদ, হাতে লেখা ID-র বদলে reference, X-generated.tf মুছে ফেলো
৫. মেলাও      terraform plan  →  "N to import, 0 to add, 0 to change, 0 to destroy"
৬. তোলো       terraform apply
৭. প্রমাণ     terraform plan  →  "No changes"
৮. রাখো       git add <files> → commit → push → PR → merge
```

**থামার নিয়ম:** ধাপ ৫-এ `change` বা `destroy` শূন্য না হলে, বা `must be replaced` / `-/+` দেখলে — **apply না।** আগে বোঝো কেন।

**পরিষ্কার করার সময় বাদ দাও:** `arn`, `id`, `region`, `owner_id`, `tags_all`, `= null` লাইন, `= []` খালি তালিকা, Outposts/IPv6-এর setting যা ব্যবহার করো না।

**কখনো Terraform-এ আনবে না:** `terraform-fahim` user (Terraform নিজেই এটা দিয়ে চলে), `nexaknow-tfstate-*` bucket (খাতা নিজেই এখানে)।

---

## ২. আজ কী কী import হলো (৫৫টা)

| অংশ | কয়টা | ফাইল |
|---|---|---|
| SNS topic | ১ | `sns.tf` |
| ECR repo + lifecycle | ৪ | `ecr.tf` |
| S3 bucket + versioning/encryption/public-block/lifecycle | ১৩ | `s3.tf`, `s3-imports.tf` |
| IAM: OIDC, GitHub role, EC2 role, tunnel user, policies | ১৪ | `iam-*.tf`, `iam-imports.tf` |
| Network: VPC, IGW, 4 subnet, 3 route table, 4 association, S3 endpoint, 2 SG, 5 rule | ২১ | `network.tf`, `security-groups.tf`, `network-imports.tf` |
| EC2 + DLM snapshot policy | ২ | `ec2.tf`, `user-data.sh`, `ec2-imports.tf` |

---

## ৩. Command-গুলো, কেন

### খোঁজার command (শুধু পড়ে, বদলায় না)

```bash
# IAM: role-এর policy-র নাম
aws iam list-role-policies --role-name nexaknow-ec2-role
aws iam list-attached-role-policies --role-name nexaknow-ec2-role

# Network: subnet, gateway, route table, SG rule
aws ec2 describe-subnets --filters Name=vpc-id,Values=vpc-0c8606777a3ce3a09 --query 'Subnets[].[SubnetId,CidrBlock,MapPublicIpOnLaunch]' --output text
aws ec2 describe-internet-gateways --filters Name=attachment.vpc-id,Values=vpc-0c8606777a3ce3a09 --query 'InternetGateways[].InternetGatewayId' --output text
aws ec2 describe-route-tables --filters Name=vpc-id,Values=vpc-0c8606777a3ce3a09 --query 'RouteTables[].[RouteTableId,Associations[].SubnetId]' --output text
aws ec2 describe-security-group-rules --filters Name=group-id,Values=sg-0bc2a257fd3cf063f --query 'SecurityGroupRules[].[SecurityGroupRuleId,IsEgress,FromPort,CidrIpv4]' --output text

# NAT gateway আছে কিনা (থাকলে ~$45/মাস, আমাদের নেই)
aws ec2 describe-nat-gateways --filter Name=vpc-id,Values=vpc-0c8606777a3ce3a09 --query 'NatGateways[].[NatGatewayId,State]' --output text

# EC2, DLM
aws ec2 describe-instances --instance-ids i-073e30dabc8b578e4 --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' --output text
aws dlm get-lifecycle-policies --query 'Policies[].[PolicyId,Description,State]' --output text

# পুরো account-এ কী আছে (audit)
aws resourcegroupstaggingapi get-resources --query 'ResourceTagMappingList[].ResourceARN' --output text | tr '\t' '\n'
```

`--query` = শুধু যে কলাম চাই সেটা, `--output text` = পড়ার সহজ ফরম্যাট।

### Terraform command

```bash
terraform init                                   # provider নামানো, S3 খাতার সাথে জোড়া (একবার)
terraform plan                                   # কী বদলাবে দেখা
terraform plan -generate-config-out=X.tf         # AWS পড়ে খসড়া কোড লেখা (import-এর সময়)
terraform apply                                  # করা (yes লিখতে হয়)
terraform plan | tail -3                         # শুধু শেষের সারাংশ
terraform state list                             # খাতায় কী কী আছে
terraform state rm <name>                        # খাতা থেকে নাম কাটা (AWS-এ কিছু মোছে না)
```

### ফাইল লেখা/যাচাই

```bash
cat > file.tf << 'EOF'      # নতুন ফাইল (আগেরটা মুছে)
cat >> file.tf << 'EOF'     # আগের ফাইলের শেষে যোগ   ← > আর >> এর পার্থক্যই আজকের incident
wc -l file.tf               # লাইন গুনে paste পুরো পৌঁছেছে কিনা
grep -c "^import" file.tf   # import কয়টা
grep -c "TempEcr" file.tf   # কিছু মুছেছি কিনা (0 চাই)
```

### Git

```bash
git status --short                               # কী বদলেছে
git add <নির্দিষ্ট ফাইল>                          # কখনো git add . না
git commit -m "infra: ..."
git push
git mv old new                                   # rename, git-কে জানিয়ে
```

---

## ৪. কোড দিয়ে AWS বদলানো — আজ দুইবার

| কী | কীভাবে | plan-এ |
|---|---|---|
| পুরনো `TempEcrPushForTesting` অনুমতি মোছা | `iam-ec2.tf`-এ ৭ লাইন মুছলাম | `1 to change` |
| বাসার IP বদল (193.119… → 49.184…) | `security-groups.tf`-এ `fahim_ip` এক লাইন | `1 to change` |

Console-এ না গিয়ে, git-এ ইতিহাস সহ। IP বদলালে এখন থেকে: perl/edit → plan → apply → commit, ২ মিনিট।

---

## ৫. আজকের incident (viva-র গল্প)

**কী হলো:** `network-imports.tf`-এ ২১টার জায়গায় ৯টা import ছিল (`>>`-এর বদলে `>` গিয়ে প্রথম ১২টা মুছে গিয়েছিল)। plan না দেখে apply হলো। Terraform নকল VPC বানাল, আর যে ৯টা আসল জিনিস import হয়েছিল (SG rule, route association) সেগুলোকে নকলে সরিয়ে **আসল সার্ভারের সব network নিয়ম মুছে দিল।** সার্ভার `ConnectionLost`।

**কীভাবে ধরলাম:** EC2 import-এর plan-এ `subnet_id … forces replacement` — খাতার subnet ID আসলের সাথে মিলছিল না। `terraform state list` আর `describe-vpcs`-এ দুটো `nexaknow-vpc`।

**কী বাঁচাল:** `prevent_destroy = true` — Terraform সার্ভার মুছতে চেয়েও পারেনি।

**কীভাবে সারালাম (ক্রম জরুরি):**
1. আগে সংযোগ: CLI দিয়ে egress rule, port 80, route association ফেরত → ২ মিনিটে `Online`
2. `terraform state rm` দিয়ে খাতা থেকে ২১টা নকল কাটা
3. script দিয়ে নকল VPC মোছা (দুই তালা: আসল ID দিলে থামে, ভেতরে EC2 থাকলে থামে)
4. import list পুরো নতুন করে, plan পড়ে, তারপর apply: `18 imported, 3 added, 0 changed, 0 destroyed`

**শিক্ষা:**
- plan-এর output **পড়ে** apply; "done" যথেষ্ট না
- `>` আর `>>` — প্রতিটা automated edit-এর পর `grep`/`wc -l`
- Grafana alert আসেনি, কারণ alert-এর পথ (SNS) সার্ভারের সাথেই কাটা পড়েছিল → monitoring-এর একটা অংশ **বাইরে** থাকা দরকার (Route 53 health check / CloudWatch StatusCheckFailed alarm)
- নকল network-এর খরচ $0 ছিল (NAT নেই) — তবু ফেলে রাখা না, ২ VPC = ভবিষ্যতের confusion

---

## ৬. `ec2.tf`-এ দুটো তালা, কেন

```hcl
lifecycle {
  prevent_destroy = true              # ভুলেও সার্ভার মোছা যাবে না
  ignore_changes  = [ami, user_data]  # নতুন image বা script বদলালেও চলমান সার্ভার rebuild না
}
```

`user_data` শুধু প্রথম boot-এ চলে, পরে বদলালে লাভ নেই, উল্টো Terraform rebuild চাইত।

---

## ৭. জানা ফাঁক (ইচ্ছা করে রাখা, viva-তে নিজে বলো)

| ফাঁক | কেন এখন না | কবে |
|---|---|---|
| EC2 disk `encrypted = false` | চলমান সার্ভারে বদলানো যায় না, নতুন disk লাগে | পরের rebuild-এ `true` |
| `user-data.sh` শুধু Docker + swap বসায় | AWS CLI, `/opt/nexaknow`, cron হাতে করা হয়েছিল | rebuild drill-এর আগে পূর্ণ করা |
| SG-এর description `"EC2 - only from ALB"` আসলে এখন "from Fahim's IP" | description বদলালে SG rebuild হয় | ALB বানানোর সময় |
| account ID ৬ জায়গায় hardcoded | কাজ করে | variable-এ নেওয়া (ছোট কাজ) |

---

## ৮. কী বাকি

### Terraform
- [ ] `terraform plan` শেষবার → `No changes` (আজ শেষ যাচাই)
- [ ] PR merge হয়েছে কিনা দেখা
- [ ] account ID → variable
- [ ] GitHub Actions-এ PR-এ `terraform plan` দেখানো (J7)

### Backup
- [ ] **Restore drill** — S3 থেকে dump নামিয়ে `restore_test` DB-তে ফেরত আনা, `\dt` মিলিয়ে, তারপর `dropdb restore_test` (কখনো `dropdb nexaknow` না)
- [ ] `tail -1 deploy/start.sh` — cron-এর লাইন commit হয়েছে কিনা

### Demo-র আগে (সরাসরি Terraform-এ, enable flag সহ, ALB ≈$20 + WAF ≈$10/মাস)
- [ ] ALB + ACM HTTPS + Route 53 domain + WAF
- [ ] ALB→EC2 port 80 rule, Fahim-IP rule বাদ
- [ ] বাইরে থেকে health check (আজকের শিক্ষা)
- [ ] আসল Clerk login (Tariqul) — demo login যেকোনো password নেয়, public করা যাবে না

### Housekeeping
- [ ] Identity Center SSO + MFA ঠিক করে `terraform-fahim`-এর static key মোছা
- [ ] সব `.tf` লাইন ধরে পড়া (viva)
- [ ] Problems-and-Solutions ডকুমেন্টে আজকের incident = সমস্যা #27

### নিজের
- [ ] **WIL311 proposal — Week 3 রবিবার**
