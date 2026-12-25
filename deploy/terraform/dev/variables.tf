variable "region" {
  description = "AWS region of the stage (passed by cd/tf-dev.sh)."
  type        = string
}

variable "stage" {
  description = "Stage name; only dev is applied from this folder."
  type        = string
  default     = "dev"
  validation {
    condition     = var.stage == "dev"
    error_message = "This folder is the dev stage only."
  }
}

variable "database_mode" {
  description = "instance: one RDS PostgreSQL instance (works on the AWS free plan). aurora: Aurora PostgreSQL Serverless v2, as planned for later stages."
  type        = string
  default     = "instance"
  validation {
    condition     = contains(["instance", "aurora"], var.database_mode)
    error_message = "database_mode is instance or aurora."
  }
}

variable "database_instance_class" {
  description = "Instance class when database_mode is instance."
  type        = string
  default     = "db.t4g.micro"
}

variable "api_domains" {
  description = "Each service API's domain, added as a CloudFront route /api/<service>/* once the service exists."
  type        = map(string)
  default     = {}
}

variable "image_tag" {
  description = "Image tag the functions start on (the pipeline moves them later; Terraform ignores later moves)."
  type        = string
}

variable "email_sender_exists" {
  description = "True when the sender is already verified in this account and managed elsewhere: it is only read, never changed."
  type        = bool
  default     = false
}

variable "email_sender" {
  description = "Email sender address the product owner controls; empty leaves email not configured (006 T28)."
  type        = string
  default     = ""
}

variable "support_email" {
  description = "Where new template requests are emailed (008 T11); empty saves requests without email."
  type        = string
  default     = ""
}

variable "ai_region" {
  description = "Region where Copilot's model runs on Amazon Bedrock (010 T10); empty means the stage's region."
  type        = string
  default     = ""
}

variable "ai_model" {
  description = "Bedrock model id for Copilot; empty keeps the service default."
  type        = string
  default     = ""
}

variable "ai_monthly_tokens" {
  description = "Copilot tokens per organisation and calendar month; empty keeps the service default."
  type        = string
  default     = ""
}

variable "sms" {
  description = "Mobile sign-in codes by SMS (009): enable only after the runbook's SMS steps (sandbox, spend limit, DLT registration)."
  type = object({
    enabled            = bool
    sender_id          = optional(string, "")
    entity_id          = optional(string, "")
    template_id        = optional(string, "")
    verify_template_id = optional(string, "")
  })
  default = { enabled = false }
}

variable "alert_email" {
  description = "Who is emailed when an alarm starts or clears; empty sends to nobody. Keep it in local.auto.tfvars."
  type        = string
  default     = ""
}

variable "edge_guard" {
  description = "Whether the APIs refuse calls that did not come through the site (026). Set to false for the first apply of a stage: CloudFront must send the header before the APIs ask for it."
  type        = bool
  default     = true
}

variable "staff_tenant" {
  description = "Code of GetAudits' own company on this stage (027). Its people are the staff who see the Staff pages. Empty: nobody is staff and the staff routes answer 404."
  type        = string
  default     = ""
}
