
# Route table links: id = "subnet/routetable" / পাড়া-রাস্তার জোড়া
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
# Guard rules: id = sgr-... / পাহারাদারের নিয়ম
import {
  to = aws_vpc_security_group_ingress_rule.ec2_http_from_fahim
  id = "sgr-02a2ca571aed9790f"
}
import {
  to = aws_vpc_security_group_egress_rule.ec2_all_out
  id = "sgr-0920086dcfa8bbb3f"
}
import {
  to = aws_vpc_security_group_ingress_rule.alb_https
  id = "sgr-055f665c729e9d52a"
}
import {
  to = aws_vpc_security_group_ingress_rule.alb_http
  id = "sgr-0d9fce175b9b04326"
}
import {
  to = aws_vpc_security_group_egress_rule.alb_all_out
  id = "sgr-0fca400bd9d161963"
}
