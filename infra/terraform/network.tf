# Network: VPC, gateway, 4 subnets, route tables, S3 shortcut
# নেটওয়ার্ক: VPC, বাইরের দরজা, ৪টা পাড়া, রাস্তার নির্দেশ, S3 শর্টকাট

resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = { Name = "nexaknow-vpc" }
}

# The door to the internet / বাইরে যাওয়ার দরজা
resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "nexaknow-igw" }
}

# Public subnets: EC2 lives here, ALB will too / পাবলিক পাড়া
resource "aws_subnet" "public_a" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.0.0/20"
  availability_zone       = "ap-southeast-2a"
  map_public_ip_on_launch = true
  tags                    = { Name = "nexaknow-subnet-public1-ap-southeast-2a" }
}

resource "aws_subnet" "public_b" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.16.0/20"
  availability_zone       = "ap-southeast-2b"
  map_public_ip_on_launch = true
  tags                    = { Name = "nexaknow-subnet-public2-ap-southeast-2b" }
}

# Private subnets: empty for now (future RDS) / প্রাইভেট পাড়া, আপাতত খালি
resource "aws_subnet" "private_a" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.128.0/20"
  availability_zone = "ap-southeast-2a"
  tags              = { Name = "nexaknow-subnet-private1-ap-southeast-2a" }
}

resource "aws_subnet" "private_b" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.144.0/20"
  availability_zone = "ap-southeast-2b"
  tags              = { Name = "nexaknow-subnet-private2-ap-southeast-2b" }
}

# Public route table: everything else goes out the door
# পাবলিক রাস্তা: বাকি সব ঠিকানা দরজা দিয়ে বাইরে
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
  tags = { Name = "nexaknow-rtb-public" }
}

# Private route tables: no internet route (no NAT, saves ~$45/month)
# প্রাইভেট রাস্তা: internet-এর পথ নেই (NAT নেই, টাকা বাঁচে)
resource "aws_route_table" "private_a" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "nexaknow-rtb-private1-ap-southeast-2a" }
}

resource "aws_route_table" "private_b" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "nexaknow-rtb-private2-ap-southeast-2b" }
}

# Which subnet uses which route table / কোন পাড়া কোন রাস্তা মানে
resource "aws_route_table_association" "public_a" {
  subnet_id      = aws_subnet.public_a.id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table_association" "public_b" {
  subnet_id      = aws_subnet.public_b.id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table_association" "private_a" {
  subnet_id      = aws_subnet.private_a.id
  route_table_id = aws_route_table.private_a.id
}

resource "aws_route_table_association" "private_b" {
  subnet_id      = aws_subnet.private_b.id
  route_table_id = aws_route_table.private_b.id
}

# Free S3 shortcut inside AWS / S3-তে যাওয়ার বিনামূল্যের শর্টকাট
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.ap-southeast-2.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private_a.id, aws_route_table.private_b.id]
  tags              = { Name = "nexaknow-vpce-s3" }
}
