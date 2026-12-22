# PostgreSQL 16 in the private subnets. The master password has letters and digits only, so it
# is safe inside a connection URL (migrations). database_mode picks a single instance (free plan)
# or Aurora Serverless v2 (ADR-006). Each service's RDS Proxy group may reach the database.
resource "random_password" "database" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "database" {
  name                    = "${local.name}-database-master"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret_version" "database" {
  secret_id = aws_secretsmanager_secret.database.id
  secret_string = jsonencode({
    username = "postgres"
    password = random_password.database.result
    engine   = "postgres"
    host     = local.database_host
    port     = 5432
    dbname   = "getaudits"
  })
}

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_security_group" "database" {
  name        = "${local.name}-database"
  description = "GetAudits database"
  vpc_id      = aws_vpc.main.id
}

# One security group per service proxy; each may reach the database port.
resource "aws_security_group" "proxy" {
  for_each    = toset(local.services)
  name        = "${local.name}-${each.key}-proxy"
  description = "${each.key} RDS Proxy"
  vpc_id      = aws_vpc.main.id
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_vpc_security_group_ingress_rule" "proxy_to_database" {
  for_each                     = aws_security_group.proxy
  security_group_id            = aws_security_group.database.id
  referenced_security_group_id = each.value.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "${each.key} proxy to database"
}

resource "aws_db_instance" "main" {
  count                      = var.database_mode == "instance" ? 1 : 0
  identifier                 = local.name
  engine                     = "postgres"
  engine_version             = "16"
  instance_class             = var.database_instance_class
  allocated_storage          = 20
  storage_type               = "gp3"
  storage_encrypted          = true
  db_name                    = "getaudits"
  username                   = "postgres"
  password                   = random_password.database.result
  db_subnet_group_name       = aws_db_subnet_group.main.name
  vpc_security_group_ids     = [aws_security_group.database.id]
  backup_retention_period    = 1
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = "${local.name}-final"
  auto_minor_version_upgrade = true
}

resource "aws_rds_cluster" "main" {
  count                     = var.database_mode == "aurora" ? 1 : 0
  cluster_identifier        = local.name
  engine                    = "aurora-postgresql"
  engine_version            = "16.9"
  database_name             = "getaudits"
  master_username           = "postgres"
  master_password           = random_password.database.result
  db_subnet_group_name      = aws_db_subnet_group.main.name
  vpc_security_group_ids    = [aws_security_group.database.id]
  storage_encrypted         = true
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.name}-final"
  serverlessv2_scaling_configuration {
    min_capacity = 0.5
    max_capacity = 2
  }
}

resource "aws_rds_cluster_instance" "writer" {
  count              = var.database_mode == "aurora" ? 1 : 0
  identifier         = "${local.name}-writer"
  cluster_identifier = aws_rds_cluster.main[0].id
  instance_class     = "db.serverless"
  engine             = aws_rds_cluster.main[0].engine
  engine_version     = aws_rds_cluster.main[0].engine_version
}

locals {
  database_host = var.database_mode == "instance" ? aws_db_instance.main[0].address : aws_rds_cluster.main[0].endpoint
}
