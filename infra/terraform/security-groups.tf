# Security groups (guards) and their rules, one resource per rule
# পাহারাদার আর তাদের নিয়ম, প্রতিটা নিয়ম আলাদা

locals {
  # Fahim's current home IP. Changes often: edit here, then apply
  # তোমার বাসার IP, বদলালে শুধু এই লাইন বদলাও
  fahim_ip = "112.213.138.236/32"
}

# --- EC2 guard / EC2-এর পাহারাদার ---
resource "aws_security_group" "ec2" {
  name        = "nexaknow-sg-ec2"
  description = "EC2 - only from ALB" # do not edit: changing it rebuilds the group
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "ec2_http_from_fahim" {
  security_group_id = aws_security_group.ec2.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = local.fahim_ip
}

resource "aws_vpc_security_group_egress_rule" "ec2_all_out" {
  security_group_id = aws_security_group.ec2.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# --- ALB guard (no ALB yet) / ALB-র পাহারাদার (ALB এখনো নেই) ---
resource "aws_security_group" "alb" {
  name        = "nexaknow-sg-alb"
  description = "ALB - HTTPS from internet" # do not edit
  vpc_id      = aws_vpc.main.id
  tags        = { Project = "nexaknow" }
}

resource "aws_vpc_security_group_ingress_rule" "alb_https" {
  security_group_id = aws_security_group.alb.id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = local.fahim_ip
}

resource "aws_vpc_security_group_ingress_rule" "alb_http" {
  security_group_id = aws_security_group.alb.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = local.fahim_ip
}

resource "aws_vpc_security_group_egress_rule" "alb_all_out" {
  security_group_id = aws_security_group.alb.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# EC2 accepts web traffic from the ALB (its security group), not from the internet
# EC2-তে port 80 শুধু ALB-র পাহারাদারের মাধ্যমে
resource "aws_vpc_security_group_ingress_rule" "ec2_http_from_alb" {
  security_group_id            = aws_security_group.ec2.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
  referenced_security_group_id = aws_security_group.alb.id
}
