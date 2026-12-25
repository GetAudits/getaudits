# Alarms reach a person: every alarm publishes here, and the address in alert_email gets a mail
# when one starts and when it clears. SNS asks that address to confirm before it sends anything.
resource "aws_sns_topic" "alerts" {
  name         = "${local.name}-alerts"
  display_name = "GetAudits alerts"
}

resource "aws_sns_topic_policy" "alerts" {
  arn = aws_sns_topic.alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AlarmsOnly"
      Effect    = "Allow"
      Principal = { Service = "cloudwatch.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.alerts.arn
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_sns_topic_subscription" "alerts" {
  count     = var.alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# The database is one shared part: when it is full or saturated every service fails with it.
locals {
  database_dimensions = var.database_mode == "aurora" ? { DBClusterIdentifier = local.name } : { DBInstanceIdentifier = local.name }
}

resource "aws_cloudwatch_metric_alarm" "database_cpu" {
  alarm_name          = "${local.name}-database-cpu"
  alarm_description   = "The database has been busy for 15 minutes; look for a slow query in its performance page."
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  dimensions          = local.database_dimensions
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 3
  threshold           = 85
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# Aurora grows its own storage; an instance has a fixed disk, and a full one stops writes.
resource "aws_cloudwatch_metric_alarm" "database_storage" {
  count               = var.database_mode == "aurora" ? 0 : 1
  alarm_name          = "${local.name}-database-storage"
  alarm_description   = "The database has under 3 GB of disk left; raise allocated_storage before it is full."
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  dimensions          = local.database_dimensions
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 3221225472
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
