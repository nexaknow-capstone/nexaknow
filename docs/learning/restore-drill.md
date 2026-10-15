# Restore Drill — backup থেকে database ফেরত আনার পরীক্ষা

**এক লাইনে:** নামাও → খালি database বানাও → ভেতরে দাও → ঢালো → দুটো মেলাও → মুছে ফেলো

প্রথম drill: ১৫ অক্টোবর ২০২৬ — **PASS**

---

## কেন করি

রোজ রাতে backup S3-তে যায়। কিন্তু সেই ফাইল থেকে database **সত্যিই ফেরত আনা যায় কিনা**, না চালিয়ে বোঝার উপায় নেই। Codeforces-এ sample test না চালিয়ে submit করার মতো। drill = sample test চালানো।

**নিয়ম:** আসল database `nexaknow` কখনো ছোঁয়া হয় না। পাশে আলাদা `restore_test` বানিয়ে তাতে ঢালা হয়, শেষে মুছে ফেলা হয়।

⚠️ কোথাও `dropdb nexaknow` লিখবে না। শুধু `restore_test`।

---

## আগে বোঝো: দুটো ছাঁচ

**`aws s3 <কাজ> <জায়গা>`** — AWS-এর S3-তে কাজ।

**`sudo docker exec nexaknow-postgres-1 <command>`** — database একটা container-এর ভেতরে থাকে। বাইরে থেকে সরাসরি ছোঁয়া যায় না, তাই "ভেতরে গিয়ে" command চালাই। ডানদিকের অংশটাই আসল কাজ।

| ছোট নাম | মানে |
|---|---|
| `-U nexaknow` | database-এর এই user হিসেবে |
| `-d <নাম>` | এই database-এ |

---

## শুরু: সার্ভারে ঢোকো (Mac থেকে)

```bash
aws ssm start-session --target i-073e30dabc8b578e4
```

এরপর সব command **EC2-তে**।

ঘড়ি শুরু (RTO মাপার জন্য):
```bash
date
```

---

## ধাপ ১ — নামাও

S3-তে কোন backup আছে দেখো, তারপর সবচেয়ে নতুনটা সার্ভারে নামাও।

```bash
aws s3 ls s3://nexaknow-backups-663505294237/postgres/
```
```bash
aws s3 cp s3://nexaknow-backups-663505294237/postgres/nexaknow-YYYY-MM-DD.dump /tmp/restore.dump
```
```bash
ls -l /tmp/restore.dump
```

`YYYY-MM-DD`-এর জায়গায় তালিকার শেষ তারিখ। `cp` = copy, S3 থেকে সার্ভারের `/tmp`-এ।

✅ সফল: `ls -l`-এ ফাইলের আকার S3-র তালিকার সাথে মেলে।

---

## ধাপ ২ — খালি database বানাও

ফেরত আনার জন্য একটা নতুন, খালি জায়গা।

```bash
sudo docker exec nexaknow-postgres-1 createdb -U nexaknow restore_test
```

✅ সফল: কিছুই দেখায় না।

---

## ধাপ ৩ — ভেতরে দাও

ফাইলটা এখন সার্ভারে, কিন্তু database container-এর **ভেতরে** থাকে, বাইরের ফাইল দেখতে পায় না। তাই ভেতরে কপি করি।

```bash
sudo docker cp /tmp/restore.dump nexaknow-postgres-1:/tmp/restore.dump
```

`docker cp <বাইরে> <container>:<ভেতরে>`

✅ সফল: `Successfully copied ...`

---

## ধাপ ৪ — ঢালো

backup ফাইলের সব table আর data খালি database-এ বসাও।

```bash
sudo docker exec nexaknow-postgres-1 pg_restore -U nexaknow -d restore_test --no-owner /tmp/restore.dump
```

| অংশ | মানে |
|---|---|
| `pg_restore` | backup ঢালার program |
| `-d restore_test` | **পরীক্ষার** database-এ (আসলটায় না) |
| `--no-owner` | ফাইলে লেখা মালিকানার তথ্য বাদ দাও |

✅ সফল: কিছুই দেখায় না। error এলে backup-এ সমস্যা।

---

## ধাপ ৫ — দুটো মেলাও

আসল আর ফেরত আনা database-এ একই table আছে কিনা, প্রতিটায় কয়টা লাইন।

আসল:
```bash
sudo docker exec nexaknow-postgres-1 psql -U nexaknow -d nexaknow -c "SELECT table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text::int AS rows FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1"
```

ফেরত আনা (শুধু `-d restore_test` আলাদা):
```bash
sudo docker exec nexaknow-postgres-1 psql -U nexaknow -d restore_test -c "SELECT table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text::int AS rows FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1"
```

`psql` = database-কে প্রশ্ন করার program, `-c` = এই প্রশ্নটা চালাও। লম্বা SELECT-এর কাজ শুধু: **প্রতিটা table-এর নাম আর লাইন সংখ্যা।**

Extension (যেমন pgvector) দুটোতেই এক কিনা:
```bash
sudo docker exec nexaknow-postgres-1 psql -U nexaknow -d nexaknow -c '\dx'
```
```bash
sudo docker exec nexaknow-postgres-1 psql -U nexaknow -d restore_test -c '\dx'
```

✅ সফল:
- table-এর নাম **হুবহু** এক
- লাইন সংখ্যা প্রায় এক (আসলটায় একটু বেশি হতে পারে — backup-এর পরে নতুন data)
- extension-এর তালিকা এক

ঘড়ি থামাও:
```bash
date
```

---

## ধাপ ৬ — মুছে ফেলো

```bash
sudo docker exec nexaknow-postgres-1 dropdb -U nexaknow restore_test
```
```bash
sudo docker exec nexaknow-postgres-1 rm /tmp/restore.dump
```
```bash
rm /tmp/restore.dump
```

যাচাই:
```bash
sudo docker exec nexaknow-postgres-1 psql -U nexaknow -l
```

✅ সফল: তালিকায় `nexaknow` আছে, `restore_test` নেই। (`postgres`, `template0`, `template1` Postgres-এর নিজের, সবসময় থাকে।)

---

## দুটো সংখ্যা (viva)

| | মানে | NexaKnow |
|---|---|---|
| **RPO** | সবচেয়ে খারাপ ক্ষেত্রে কতটা data হারাতে পারে | ২৪ ঘণ্টা (রাতে একবার backup) |
| **RTO** | ফেরত আনতে কত সময় | ~৫ মিনিটের কম (পরের drill-এ একটানা মাপতে হবে) |

---

## ১৫ অক্টোবরের drill-এর ফলাফল

| table | আসল | ফেরত আনা |
|---|---|---|
| alembic_version | 1 | 1 |
| audit_events | 0 | 0 |
| users | 0 | 0 |

**PASS** — backup ফাইল সুস্থ, ফেরত আনা যায়।

**সীমাবদ্ধতা:** database প্রায় খালি, pgvector এখনো চালু হয়নি। আসল data আর AI-র অংশ এলে drill আবার করতে হবে।

**বাড়তি আবিষ্কার:** S3-তে ১৪ তারিখের backup নেই। `journalctl --list-boots` দেখাল সার্ভার ১৪ তারিখ ১৩:২৭ থেকে ১৫ তারিখ ০৭:২২ UTC পর্যন্ত বন্ধ ছিল, তাই ১৬:০০-র backup চলেনি। ১২ দিনে ১৪ বার চালু-বন্ধ; backup বসানোর পর ৩ রাতে মাত্র ১ বার স্বয়ংক্রিয় backup সফল। কোনো alert এটা ধরেনি (সার্ভারের সাথে alert-ও বন্ধ ছিল)।

**ব্যবস্থা:** "Stop server" workflow — বন্ধ করার আগে backup নেবে, backup ব্যর্থ হলে বন্ধ করবে না।

---

## কত ঘন ঘন

- মাসে একবার
- database-এর গঠন বদলালে (নতুন table, pgvector)
- backup-এর নিয়ম বদলালে
