# deployment_config_generator.py
import json
import os
from typing import Dict, List, Optional
from dataclasses import dataclass
@dataclass
class EC2InstanceConfig:
    """Configuration for EC2 instance"""
    instance_name: str
    instance_type: str
    ami_id: str
    region: str = "us-east-1"
    key_name: Optional[str] = None
    root_volume_size: int = 20
    def to_dict(self):
        return {
            'instance_name': self.instance_name,
            'instance_type': self.instance_type,
            'ami_id': self.ami_id,
            'region': self.region,
            'key_name': self.key_name,
            'root_volume_size': self.root_volume_size
        }
class TerraformGenerator:
    """Generate Terraform files"""
    def __init__(self, config: EC2InstanceConfig):
        self.config = config
    def generate_provider(self):
        """Generate provider.tf"""
        return f'''terraform {{
  required_version = ">= 1.0"
  required_providers {{
    aws = {{
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }}
  }}
}}
provider "aws" {{
  region = "{self.config.region}"
}}
'''    
    def generate_variables(self):
        """Generate variables.tf"""
        return f'''variable "region" {{
  description = "AWS region"
  type        = string
  default     = "{self.config.region}"
}}
variable "instance_name" {{
  description = "Name of the EC2 instance"
  type        = string
  default     = "{self.config.instance_name}"
}}
variable "instance_type" {{
  description = "EC2 instance type"
  type        = string
  default     = "{self.config.instance_type}"
}}
variable "ami_id" {{
  description = "AMI ID for EC2 instance"
  type        = string
  default     = "{self.config.ami_id}"
}}
variable "key_name" {{
  description = "SSH key pair name"
  type        = string
  default     = "{self.config.key_name or ''}"
}}
variable "root_volume_size" {{
  description = "Root volume size in GB"
  type        = number
  default     = {self.config.root_volume_size}
}}
'''    
    def generate_main(self):
        """Generate main.tf"""
        return '''# Security Group
resource "aws_security_group" "instance_sg" {
    name_prefix = "${var.instance_name}-"
    description = "Security group for EC2 instance"
    ingress {
        description = "SSH"
        from_port   = 22
        to_port     = 22
        protocol    = "tcp"
        cidr_blocks = ["0.0.0.0/0"]
    }
    ingress {
        description = "HTTP"
        from_port   = 80
        to_port     = 80
        protocol    = "tcp"
        cidr_blocks = ["0.0.0.0/0"]
    }
    ingress {
        description = "HTTPS"
        from_port   = 443
        to_port     = 443
        protocol    = "tcp"
        cidr_blocks = ["0.0.0.0/0"]
    }
    egress {
        description = "All outbound"
        from_port   = 0
        to_port     = 0
        protocol    = "-1"
        cidr_blocks = ["0.0.0.0/0"]
    }

    tags = {
        Name = "${var.instance_name}-sg"
    }
}

# EC2 Instance
resource "aws_instance" "main" {
    ami                    = var.ami_id
    instance_type          = var.instance_type
    key_name              = var.key_name != "" ? var.key_name : null
    vpc_security_group_ids = [aws_security_group.instance_sg.id]
    
    root_block_device {
        volume_size           = var.root_volume_size
        volume_type           = "gp3"
        delete_on_termination = true
    }
    
    tags = {
        Name = var.instance_name
    }
}
'''
    
    def generate_outputs(self):
        """Generate outputs.tf"""
        return '''output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.main.id
}

output "instance_public_ip" {
  description = "Public IP address"
  value       = aws_instance.main.public_ip
}

output "instance_private_ip" {
  description = "Private IP address"
  value       = aws_instance.main.private_ip
}

output "security_group_id" {
  description = "Security group ID"
  value       = aws_security_group.instance_sg.id
}
'''    
    def generate_all(self, output_dir="./terraform"):
        """Generate all Terraform files"""
        os.makedirs(output_dir, exist_ok=True)        
        files = {
            "provider.tf": self.generate_provider(),
            "variables.tf": self.generate_variables(),
            "main.tf": self.generate_main(),
            "outputs.tf": self.generate_outputs()
        }        
        for filename, content in files.items():
            filepath = os.path.join(output_dir, filename)
            with open(filepath, 'w') as f:
                f.write(content)
            print(f"✓ Created: {filepath}")        
        print(f"\n✅ All files created in {output_dir}")
        return output_dir

# Example usage
if __name__ == "__main__":
    # Create a simple configuration
    config = EC2InstanceConfig(
        instance_name="devops-test-1",
        instance_type="t2.micro",
        ami_id="ami-0c55b159cbfafe1f0",  # Amazon Linux 2 in us-east-1
        region="us-east-1",
        key_name="Secops-poc",  # Replace with your key name
        root_volume_size=30
    )
    
    generator = TerraformGenerator(config)
    generator.generate_all()
    
    print("\n✅ Configuration generated successfully!")
    print("\nNext steps:")
    print("1. Review the files in the terraform/ folder")
    print("2. Commit to git: git add . && git commit -m 'Initial config'")
    print("3. Push to Bitbucket: git push origin main")