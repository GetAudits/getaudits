# The event backbone (005 T17; plan A1, A3, A4): one topic every relay publishes to, and per
# consuming service a queue with a dead-letter queue after 5 receives, subscribed with the kinds
# it consumes (event_routes.json, from getaudits_shared.events.ROUTES; tools/export_event_routes.py).
locals {
  event_routes = jsondecode(file("${path.module}/event_routes.json"))
}

resource "aws_sns_topic" "events" {
  name         = "${local.name}-events"
  display_name = "GetAudits events"
}

resource "aws_sns_topic_policy" "events" {
  arn = aws_sns_topic.events.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "TlsOnly"
      Effect    = "Deny"
      Principal = "*"
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.events.arn
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_sqs_queue" "dead" {
  for_each                  = local.event_routes
  name                      = "${local.name}-${each.key}-events-dead"
  sqs_managed_sse_enabled   = true
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "events" {
  for_each                   = local.event_routes
  name                       = "${local.name}-${each.key}-events"
  sqs_managed_sse_enabled    = true
  visibility_timeout_seconds = 360
  message_retention_seconds  = 345600
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead[each.key].arn
    maxReceiveCount     = 5
  })
}

resource "aws_sqs_queue_policy" "events" {
  for_each  = aws_sqs_queue.events
  queue_url = each.value.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "sns.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = each.value.arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_sns_topic.events.arn } }
    }]
  })
}

resource "aws_sns_topic_subscription" "events" {
  for_each             = aws_sqs_queue.events
  topic_arn            = aws_sns_topic.events.arn
  protocol             = "sqs"
  endpoint             = each.value.arn
  raw_message_delivery = true
  filter_policy        = jsonencode({ kind = local.event_routes[each.key] })
}

resource "aws_cloudwatch_metric_alarm" "dead_letters" {
  for_each            = aws_sqs_queue.dead
  alarm_name          = "${each.value.name}-messages"
  alarm_description   = "Events for ${each.key} reached the dead-letter queue after 5 tries; see the consumer function's log, fix the cause, then move them back."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = each.value.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
