# SES configuration set with its events topic, and the sender identity once email_sender is set.
resource "aws_sns_topic" "email_events" {
  name         = "${local.name}-email-events"
  display_name = "GetAudits email events"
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
  count                  = var.email_sender == "" ? 0 : 1
  email_identity         = var.email_sender
  configuration_set_name = aws_sesv2_configuration_set.main.configuration_set_name
}

locals {
  email_environment = var.email_sender == "" ? {} : {
    GETAUDITS_SES_SENDER            = var.email_sender
    GETAUDITS_SES_CONFIGURATION_SET = aws_sesv2_configuration_set.main.configuration_set_name
  }
  email_statements = var.email_sender == "" ? [] : [{
    Effect    = "Allow"
    Action    = "ses:SendEmail"
    Resource  = [aws_sesv2_email_identity.sender[0].arn, aws_sesv2_configuration_set.main.arn]
    Condition = { StringEquals = { "ses:FromAddress" = var.email_sender } }
  }]
}
