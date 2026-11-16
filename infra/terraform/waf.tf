# Same 4 rules as the Console-made nexaknow-waf (backup: nexaknow-edge-backup/waf.json).
locals {
  waf_managed = {
    "AWS-AWSManagedRulesCommonRuleSet"          = { priority = 0, group = "AWSManagedRulesCommonRuleSet" }
    "AWS-AWSManagedRulesKnownBadInputsRuleSet"  = { priority = 1, group = "AWSManagedRulesKnownBadInputsRuleSet" }
    "AWS-AWSManagedRulesAmazonIpReputationList" = { priority = 2, group = "AWSManagedRulesAmazonIpReputationList" }
  }
}

resource "aws_wafv2_web_acl" "main" {
  count = local.edge
  name  = "nexaknow-waf"
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  dynamic "rule" {
    for_each = local.waf_managed
    content {
      name     = rule.key
      priority = rule.value.priority

      override_action {
        none {}
      }

      statement {
        managed_rule_group_statement {
          vendor_name = "AWS"
          name        = rule.value.group

          # Uploads are bigger than 8 KB: count this rule instead of blocking.
          dynamic "rule_action_override" {
            for_each = rule.value.group == "AWSManagedRulesCommonRuleSet" ? [1] : []
            content {
              name = "SizeRestrictions_BODY"
              action_to_use {
                count {}
              }
            }
          }
        }
      }

      visibility_config {
        cloudwatch_metrics_enabled = true
        metric_name                = rule.key
        sampled_requests_enabled   = true
      }
    }
  }

  rule {
    name     = "nexaknow-rate-limit"
    priority = 3

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "nexaknow-rate-limit"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "nexaknow-waf"
    sampled_requests_enabled   = true
  }

  tags = { Project = "nexaknow" }
}

resource "aws_wafv2_web_acl_association" "alb" {
  count        = local.edge
  resource_arn = aws_lb.app[0].arn
  web_acl_arn  = aws_wafv2_web_acl.main[0].arn
}
