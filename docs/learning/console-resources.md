# Console-এ বানানো জিনিস (পরে Terraform-এ import করতে হবে)

নিয়ম: নতুন কিছু Console-এ বানালে এখানে লেখো। tag সবসময় Project=nexaknow।

| তারিখ | জিনিস | নাম / ID | কোথায় | মন্তব্য |
|---|---|---|---|---|
| 2026-10-17 | Domain | nexaknow.com | Namecheap | ১ বছর, auto-renew বন্ধ, Fahim-এর card। Terraform-এ আসবে না (AWS-এর বাইরে) |
| 2026-10-17 | Hosted zone | nexaknow.com — Z06044772CMW7JNMTKBRZ | Route 53 | nameserver: ns-78.awsdns-09.com, ns-971.awsdns-57.net, ns-1421.awsdns-49.org, ns-1917.awsdns-47.co.uk (Namecheap-এ Custom DNS) |
| 2026-10-17 | Certificate | nexaknow.com + *.nexaknow.com — arn:aws:acm:ap-southeast-2:663505294237:certificate/dc61cd59-f9f9-4b58-9e04-666f145d184f | ACM, Sydney | DNS validation, Issued |
| 2026-10-17 | Validation CNAME | _04c3d53610f668cf16081bfafb1e6952.nexaknow.com | Route 53 | ⚠️ মুছবে না, নবায়নে লাগে |
| 2026-10-18 | Target group | nexaknow-tg — arn:aws:elasticloadbalancing:ap-southeast-2:663505294237:targetgroup/nexaknow-tg/ff0b8f1584940379 | EC2 → Target groups | HTTP:80, health /healthz, target i-073e30dabc8b578e4 |
| 2026-10-18 | ALB | nexaknow-alb — arn:aws:elasticloadbalancing:ap-southeast-2:663505294237:loadbalancer/app/nexaknow-alb/7f7797f1b65c15c8 | EC2 → Load balancers | internet-facing, public1+public2, SG nexaknow-sg-alb (SG Terraform-এ), ~$25/মাস |
| 2026-10-18 | Listener HTTPS:443 | arn:aws:elasticloadbalancing:ap-southeast-2:663505294237:listener/app/nexaknow-alb/7f7797f1b65c15c8/56ae68943d3a0e26 | ALB | forward → nexaknow-tg, cert উপরের ACM, policy ELBSecurityPolicy-TLS13-1-2-... |
| 2026-10-18 | Listener HTTP:80 | ARN নিচের command দিয়ে | ALB | redirect → HTTPS:443, 301, host/path/query অক্ষত (যাচাই: curl -sI http://nexaknow.com/login) |
| 2026-10-18 | A record (alias) | nexaknow.com → nexaknow-alb | Route 53 | alias, ALB-এর DNS nexaknow-alb-140136941.ap-southeast-2.elb.amazonaws.com |
| 2026-10-20 | WAF (web ACL) | nexaknow-waf — arn:aws:wafv2:ap-southeast-2:663505294237:regional/webacl/nexaknow-waf/d4dbb1cb-3fe9-4188-a0b1-513901d7e74f | WAF & Shield, Sydney (Regional) | ALB-এ যুক্ত। ৪ rule: Core rule set (SizeRestrictions_BODY = Count), Known bad inputs, Amazon IP reputation, rate limit 2000/5min/IP Block। logging বন্ধ। ~$9/মাস |

## মনে রাখার কথা
- Namecheap-এর verification email-এ ক্লিক (১৫ দিনের মধ্যে)
- AWS-এ Route 53 domain কেনা ব্যর্থ হয়েছিল (নতুন account-এর বিধিনিষেধ সম্ভবত), তাই Namecheap
- listener-এর ARN: aws elbv2 describe-listeners --load-balancer-arn <ALB ARN> --query 'Listeners[].[Port,ListenerArn]' --output text
- ALB-এর SG (nexaknow-sg-alb) Console-এ বানানো না, Terraform-এ আছে; এখন শুধু fahim_ip থেকে 80/443
