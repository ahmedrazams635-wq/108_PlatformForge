# Cloud integration example. It is NOT referenced by any environment, so the platform
# never creates paid resources unless someone deliberately wires it in.
resource "aws_ecr_repository" "this" {
  name                 = "platformforge/${var.application}"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = var.kms_key_arn
  }
}
