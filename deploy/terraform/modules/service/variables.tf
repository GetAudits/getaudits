variable "name" {
  description = "Stage prefix, for example getaudits-dev."
  type        = string
}
variable "service" {
  description = "Service name, for example forms."
  type        = string
}
variable "image_uri" {
  description = "ECR image URI with its tag."
  type        = string
}
variable "region" { type = string }
variable "subnet_ids" { type = list(string) }
variable "vpc_id" { type = string }
variable "database_host" { type = string }
variable "database_security_group_id" { type = string }
variable "master_password" {
  type      = string
  sensitive = true
}
variable "cognito_issuer" { type = string }
variable "cognito_client_id" { type = string }
variable "api_environment" {
  description = "Extra settings for the API function."
  type        = map(string)
  default     = {}
}
variable "event_environment" {
  description = "Extra settings for every event function (relay, consumer, internal, sweepers)."
  type        = map(string)
  default     = {}
}
variable "streaming" {
  description = "Answer through a streaming function URL instead of an HTTP API (copilot, 010 T10)."
  type        = bool
  default     = false
}
variable "relay" {
  description = "The service has an outbox relay that publishes to events_topic_arn. A plain flag, so plans know it before the topic exists."
  type        = bool
  default     = false
}
variable "events_topic_arn" {
  description = "The events topic; required when relay is true."
  type        = string
  default     = null
}
variable "queue_functions" {
  description = "Functions fed by an SQS queue: suffix => { module, queue_arn } (consumer, notifications ses)."
  type = map(object({
    module    = string
    queue_arn = string
  }))
  default = {}
}
variable "migrate_environment" {
  description = "Extra settings for the migration function."
  type        = map(string)
  default     = {}
}
variable "internal" {
  description = "Whether the service has an internal function other services invoke."
  type        = bool
  default     = false
}
variable "sweepers" {
  description = "Scheduled functions: suffix => { module, minutes, environment }."
  type = map(object({
    module      = string
    schedule    = string
    timeout     = optional(number, 60)
    environment = optional(map(string), {})
  }))
  default = {}
}
variable "policy_statements" {
  description = "Extra IAM statements for the service's functions (buckets, other functions, SES, Bedrock)."
  type        = any
  default     = []
}
variable "http_functions" {
  description = "More HTTP functions from the image (public API v1, 013 T6): name suffix to app module and environment. They run like the API function."
  type = map(object({
    module      = string
    environment = optional(map(string), {})
  }))
  default = {}
}

variable "own_access_keys" {
  description = "The http functions read access grant keys from this service's own API (the platform's public functions); others get GETAUDITS_ACCESS_JWKS_URL in their environment."
  type        = bool
  default     = false
}

variable "migrate_uses_app_url" {
  description = "Give the migration function the app role's database URL too (analytics backfill, 007)."
  type        = bool
  default     = false
}
variable "alert_topic_arn" {
  description = "Where this service's alarms are sent."
  type        = string
}
