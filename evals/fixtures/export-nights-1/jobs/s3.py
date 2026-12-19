import boto3


def upload(path, bucket, key):
    boto3.client("s3").upload_file(path, bucket, key)
