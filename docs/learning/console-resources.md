# Console-এ বানানো জিনিস (পরে Terraform-এ import করতে হবে)

নিয়ম: নতুন কিছু Console-এ বানালে এখানে লেখো। tag সবসময় Project=nexaknow।

| তারিখ | জিনিস | নাম / ID | কোথায় | মন্তব্য |
|---|---|---|---|---|
| 2026-10-17 | Domain | nexaknow.com | Namecheap | ১ বছর, auto-renew বন্ধ, Fahim-এর card। Terraform-এ আসবে না (AWS-এর বাইরে) |
| 2026-10-17 | Hosted zone | nexaknow.com — ZONE_ID | Route 53 | nameserver: ns-78.awsdns-09.com, ns-971.awsdns-57.net, ns-1421.awsdns-49.org, ns-1917.awsdns-47.co.uk (Namecheap-এ Custom DNS) |
| 2026-10-17 | Certificate | nexaknow.com + *.nexaknow.com — CERT_ARN | ACM, Sydney | DNS validation, Issued |
| 2026-10-17 | Validation CNAME | _04c3d53610f668cf16081bfafb1e6952.nexaknow.com | Route 53 | ⚠️ মুছবে না, নবায়নে লাগে |

## মনে রাখার কথা
- Namecheap-এর verification email-এ ক্লিক (১৫ দিনের মধ্যে)
- AWS-এ Route 53 domain কেনা ব্যর্থ হয়েছিল (নতুন account-এর বিধিনিষেধ সম্ভবত), তাই Namecheap
