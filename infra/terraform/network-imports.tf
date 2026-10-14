# Network import list (J5): "this real AWS thing = this name in code"
# নেটওয়ার্ক: আসল AWS জিনিস → কোডে নাম
import {
  to = aws_vpc.main
  id = "vpc-0c8606777a3ce3a09"
}
import {
  to = aws_internet_gateway.main
  id = "igw-021a93b8b845b6f74"
}
import {
  to = aws_subnet.public_a
  id = "subnet-02d76f0227458dbce"
}
import {
  to = aws_subnet.public_b
  id = "subnet-02803987b87d87db8"
}
import {
  to = aws_subnet.private_a
  id = "subnet-07e386c0ec71cac36"
}
import {
  to = aws_subnet.private_b
  id = "subnet-02da52de7a2870d31"
}
import {
  to = aws_route_table.public
  id = "rtb-0be3c99800ba8930a"
}
import {
  to = aws_route_table.private_a
  id = "rtb-0e0964f1b25874f7d"
}
import {
  to = aws_route_table.private_b
  id = "rtb-0037088a9035a1a07"
}
import {
  to = aws_route_table_association.public_a
  id = "subnet-02d76f0227458dbce/rtb-0be3c99800ba8930a"
}
import {
  to = aws_route_table_association.public_b
  id = "subnet-02803987b87d87db8/rtb-0be3c99800ba8930a"
}
import {
  to = aws_route_table_association.private_a
  id = "subnet-07e386c0ec71cac36/rtb-0e0964f1b25874f7d"
}
import {
  to = aws_route_table_association.private_b
  id = "subnet-02da52de7a2870d31/rtb-0037088a9035a1a07"
}
import {
  to = aws_vpc_endpoint.s3
  id = "vpce-053c8cdd39130153a"
}
import {
  to = aws_security_group.ec2
  id = "sg-0bc2a257fd3cf063f"
}
import {
  to = aws_security_group.alb
  id = "sg-066afc47ac639de20"
}
import {
  to = aws_vpc_security_group_ingress_rule.ec2_http_from_fahim
  id = "sgr-008ddd60f59f802eb"
}
import {
  to = aws_vpc_security_group_egress_rule.ec2_all_out
  id = "sgr-0a5c3145c11792e25"
}
