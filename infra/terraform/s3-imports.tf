# Already exist in AWS: adopt them (আগে থেকেই আছে, খাতায় তোলো)
import {
  to = aws_s3_bucket.deploy
  id = "nexaknow-deploy-663505294237"
}
import {
  to = aws_s3_bucket_versioning.deploy
  id = "nexaknow-deploy-663505294237"
}
import {
  to = aws_s3_bucket_public_access_block.deploy
  id = "nexaknow-deploy-663505294237"
}
import {
  to = aws_s3_bucket_server_side_encryption_configuration.deploy
  id = "nexaknow-deploy-663505294237"
}
import {
  to = aws_s3_bucket.backups
  id = "nexaknow-backups-663505294237"
}
import {
  to = aws_s3_bucket_versioning.backups
  id = "nexaknow-backups-663505294237"
}
import {
  to = aws_s3_bucket_public_access_block.backups
  id = "nexaknow-backups-663505294237"
}
import {
  to = aws_s3_bucket_server_side_encryption_configuration.backups
  id = "nexaknow-backups-663505294237"
}
import {
  to = aws_s3_bucket_lifecycle_configuration.backups
  id = "nexaknow-backups-663505294237"
}
import {
  to = aws_s3_bucket.documents
  id = "nexaknow-documents-663505294237"
}
import {
  to = aws_s3_bucket_versioning.documents
  id = "nexaknow-documents-663505294237"
}
import {
  to = aws_s3_bucket_public_access_block.documents
  id = "nexaknow-documents-663505294237"
}
import {
  to = aws_s3_bucket_server_side_encryption_configuration.documents
  id = "nexaknow-documents-663505294237"
}
