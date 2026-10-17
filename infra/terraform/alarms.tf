# CloudWatch alarms: AWS watches the server from OUTSIDE and emails via SNS.
# Grafana lives on the server, so it goes silent when the server is sick.
# বাইরে থেকে পাহারা: সার্ভার অসুস্থ হলে Grafana চুপ থাকে, CloudWatch থাকে না

# 1. AWS health checks on the instance and its hardware failed
# সার্ভার বা তার নিচের হার্ডওয়্যার AWS-এর পরীক্ষায় ফেল
resource "aws_cloudwatch_metric_alarm" "ec2_status_check" {
  alarm_name          = "nexaknow-ec2-status-check-failed"
  alarm_description   = "EC2 failed its AWS status checks for 2 minutes"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed"
  dimensions          = { InstanceId = aws_instance.app.id }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  # Server is often stopped on purpose: no data must NOT mean "broken"
  # সার্ভার প্রায়ই ইচ্ছা করে বন্ধ থাকে: data না আসা মানে "খারাপ" না
  treat_missing_data = "notBreaching"
  alarm_actions      = [aws_sns_topic.alerts.arn]
  ok_actions         = [aws_sns_topic.alerts.arn]
}

# 2. CPU busy for 15 minutes (t3 "unlimited" credits cost extra money)
# ১৫ মিনিট ধরে CPU ব্যস্ত (unlimited credit-এ বাড়তি টাকা কাটে)
resource "aws_cloudwatch_metric_alarm" "ec2_cpu_high" {
  alarm_name          = "nexaknow-ec2-cpu-high"
  alarm_description   = "EC2 CPU above 80% for 15 minutes"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  dimensions          = { InstanceId = aws_instance.app.id }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 3
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
