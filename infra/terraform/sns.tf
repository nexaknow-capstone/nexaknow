# Email alerts topic (alert-এর ডাকঘর). Grafana alerts and the nightly backup publish here.
# The email subscription is confirmed by hand in the console, so it is not managed here.
resource "aws_sns_topic" "alerts" {
  name = "nexaknow-alerts"
}

# Already exists in AWS: adopt it into the state instead of creating it
# (আগে থেকেই আছে, নতুন বানিও না, শুধু খাতায় তোলো)
import {
  to = aws_sns_topic.alerts
  id = "arn:aws:sns:ap-southeast-2:663505294237:nexaknow-alerts"
}
