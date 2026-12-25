# SES configuration set with its events topic, and the sender identity once email_sender is set.
resource "aws_sns_topic" "email_events" {
  name         = "${local.name}-email-events"
  display_name = "GetAudits email events"
}

# SES may publish its events here only for this account's configuration set; nothing may publish without TLS.
resource "aws_sns_topic_policy" "email_events" {
  arn = aws_sns_topic.email_events.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "SesPublish"
        Effect    = "Allow"
        Principal = { Service = "ses.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.email_events.arn
        Condition = {
          StringEquals = { "AWS:SourceAccount" = data.aws_caller_identity.current.account_id }
          StringLike   = { "AWS:SourceArn" = "arn:${data.aws_partition.current.partition}:ses:${var.region}:${data.aws_caller_identity.current.account_id}:configuration-set/${local.name}" }
        }
      },
      {
        Sid       = "TlsOnly"
        Effect    = "Deny"
        Principal = "*"
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.email_events.arn
        Condition = { Bool = { "aws:SecureTransport" = "false" } }
      },
    ]
  })
}

resource "aws_sesv2_configuration_set" "main" {
  configuration_set_name = local.name
  delivery_options { tls_policy = "REQUIRE" }
}

resource "aws_sesv2_configuration_set_event_destination" "topic" {
  configuration_set_name = aws_sesv2_configuration_set.main.configuration_set_name
  event_destination_name = "to-topic"
  event_destination {
    enabled              = true
    matching_event_types = ["DELIVERY", "BOUNCE", "COMPLAINT", "REJECT", "RENDERING_FAILURE"]
    sns_destination { topic_arn = aws_sns_topic.email_events.arn }
  }
}

resource "aws_sesv2_email_identity" "sender" {
  count                  = var.email_sender == "" || var.email_sender_exists ? 0 : 1
  email_identity         = var.email_sender
  configuration_set_name = aws_sesv2_configuration_set.main.configuration_set_name
}

# A sender that something else in the account owns (#671): read only, so its settings stay as they are.
data "aws_sesv2_email_identity" "existing" {
  count          = var.email_sender != "" && var.email_sender_exists ? 1 : 0
  email_identity = var.email_sender
}

locals {
  email_sender_arn = one(concat(aws_sesv2_email_identity.sender[*].arn, data.aws_sesv2_email_identity.existing[*].arn))
  email_environment = var.email_sender == "" ? {} : {
    GETAUDITS_SES_SENDER            = var.email_sender
    GETAUDITS_SES_CONFIGURATION_SET = aws_sesv2_configuration_set.main.configuration_set_name
  }
  email_statements = var.email_sender == "" ? [] : [{
    Effect    = "Allow"
    Action    = "ses:SendEmail"
    Resource  = [local.email_sender_arn, aws_sesv2_configuration_set.main.arn]
    Condition = { StringEquals = { "ses:FromAddress" = var.email_sender } }
  }]
}
