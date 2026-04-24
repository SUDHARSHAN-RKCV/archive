import sys
import logging
import traceback
from bs4 import BeautifulSoup
import csv
from openpyxl import load_workbook
from datetime  import date
import os
import time
import boto3
from io import BytesIO
from botocore.exceptions import ClientError
import boto3
from botocore.exceptions import NoCredentialsError, PartialCredentialsError
import configparser
 
bucket_name = 'aws-waf-logs-fx-prod'

def main():
    #fetching aws keys from 'aws_cred' profile
    region_name = 'eu-west-1'
    # session = boto3.Session(profile_name=aws_cred,region_name=region_name)
    session = boto3.Session(
    aws_access_key_id='',
    aws_secret_access_key='',
    #bucket_name = 'aws-waf-logs-fx-prod'
)
    
    s3 = session.client('s3')
 
    # Bucket name
    # File key in S3 bucket
    #file_key = 'gaps_prod/gaps_analysis_prod.xlsx'
    # Download Excel file from S3
    #response = s3.get_object(Bucket=bucket_name, Key=file_key)
    #excel_data = response['Body'].read()
    # Load Excel workbook
    #workbook = load_workbook(filename=BytesIO(excel_data))
    #print (workbook)
    #bucket_name = 'gaps-bucket'

    prefix = ''  # you can set this to 'gaps_prod/' if you only want contents under that folder
    # Create a local directory to store downloaded files
    download_dir = 'logs_downloads'
    os.makedirs(download_dir, exist_ok=True)
    
    # List and download all objects in the bucket (optionally under a prefix)
    paginator = s3.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=bucket_name, Prefix=prefix):
        if 'Contents' in page:
            for obj in page['Contents']:
                key = obj['Key']
                # Skip if the key is a "folder" (i.e., ends with '/')
                if key.endswith('/'):
                    continue
                print(f'Downloading {key}...')
    
                # Local file path
                local_file_path = os.path.join(download_dir, os.path.basename(key))
                # Download file
                s3.download_file(bucket_name, key, local_file_path)
                print(f'Saved to {local_file_path}')




main()