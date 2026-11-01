# One switch for the public edge (ALB + WAF + DNS record).
# false = nothing exists, $0. true = everything is created.
# Change it HERE and commit, so the code always matches what is running.
variable "enable_edge" {
  description = "Create the ALB, WAF and nexaknow.com record"
  type        = bool
  default     = false
}

locals {
  edge = var.enable_edge ? 1 : 0
}
