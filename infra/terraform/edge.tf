# Public edge. Every resource uses count = local.edge (see edge-switch.tf).

# Made in the Console and kept: we only look them up, no import needed.
data "aws_route53_zone" "main" {
  name         = "nexaknow.com"
  private_zone = false
}

data "aws_acm_certificate" "main" {
  domain      = "nexaknow.com"
  statuses    = ["ISSUED"]
  most_recent = true
}

resource "aws_lb_target_group" "app" {
  count    = local.edge
  name     = "nexaknow-tg-tf"
  port     = 80
  protocol = "HTTP"
  vpc_id   = aws_vpc.main.id

  health_check {
    path    = "/healthz"
    matcher = "200"
  }

  tags = { Project = "nexaknow" }
}

resource "aws_lb_target_group_attachment" "app" {
  count            = local.edge
  target_group_arn = aws_lb_target_group.app[0].arn
  target_id        = aws_instance.app.id
  port             = 80
}

resource "aws_lb" "app" {
  count              = local.edge
  name               = "nexaknow-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = [aws_subnet.public_a.id, aws_subnet.public_b.id]

  tags = { Project = "nexaknow" }
}

resource "aws_lb_listener" "https" {
  count             = local.edge
  load_balancer_arn = aws_lb.app[0].arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = data.aws_acm_certificate.main.arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app[0].arn
  }
}

resource "aws_lb_listener" "http_redirect" {
  count             = local.edge
  load_balancer_arn = aws_lb.app[0].arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type = "redirect"
    redirect {
      protocol    = "HTTPS"
      port        = "443"
      status_code = "HTTP_301"
    }
  }
}

resource "aws_route53_record" "apex" {
  count   = local.edge
  zone_id = data.aws_route53_zone.main.zone_id
  name    = "nexaknow.com"
  type    = "A"

  alias {
    name                   = aws_lb.app[0].dns_name
    zone_id                = aws_lb.app[0].zone_id
    evaluate_target_health = true
  }
}
