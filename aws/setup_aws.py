"""Provision DynamoDB tables, seed movies, and create the Amazon SNS topic for Movie Magic.

Usage:
    python aws/setup_aws.py
    python aws/setup_aws.py --region us-east-1 --reseed
"""

import argparse
import os
import sys

import boto3
from botocore.exceptions import ClientError

# Allow importing from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from services.seed_data import get_seed_movies


def ensure_table(dynamodb, table_name, key_schema, attr_defs, gsis=None):
    """Create a DynamoDB table if it does not already exist and wait until ACTIVE."""
    existing = dynamodb.meta.client.list_tables().get("TableNames", [])
    if table_name in existing:
        print(f"[OK] DynamoDB table already exists: {table_name}")
        return dynamodb.Table(table_name)

    kwargs = {
        "TableName": table_name,
        "KeySchema": key_schema,
        "AttributeDefinitions": attr_defs,
        "BillingMode": "PAY_PER_REQUEST",
    }
    if gsis:
        kwargs["GlobalSecondaryIndexes"] = gsis

    print(f"[..] Creating DynamoDB table: {table_name}...")
    table = dynamodb.create_table(**kwargs)
    table.wait_until_exists()
    print(f"[OK] Created DynamoDB table: {table_name}")
    return table


def seed_movies(movies_table, reseed=False):
    """Populate MovieMagic_Movies with initial catalog and showtimes."""
    for movie in get_seed_movies():
        movie_id = movie["movie_id"]
        if not reseed:
            resp = movies_table.get_item(Key={"movie_id": movie_id})
            if "Item" in resp:
                print(f"[SKIP] Movie already exists: {movie['title']} ({movie_id})")
                continue
        movies_table.put_item(Item=movie)
        print(f"[OK] Seeded movie: {movie['title']} ({movie_id})")


def ensure_sns_topic(sns_client, topic_name="MovieMagicBookingTopic"):
    """Create (or retrieve) the Amazon SNS topic for booking confirmations."""
    response = sns_client.create_topic(Name=topic_name)
    topic_arn = response["TopicArn"]
    print(f"[OK] SNS Topic ARN: {topic_arn}")
    return topic_arn


def main():
    parser = argparse.ArgumentParser(description="Set up Movie Magic AWS resources.")
    parser.add_argument("--region", default=Config.AWS_REGION, help="AWS region name")
    parser.add_argument(
        "--reseed",
        action="store_true",
        help="Overwrite existing seed movies in MovieMagic_Movies",
    )
    parser.add_argument(
        "--subscribe-email",
        default="",
        help="Optional admin/test email to subscribe to the SNS topic",
    )
    args = parser.parse_args()

    dynamodb = boto3.resource("dynamodb", region_name=args.region)
    sns = boto3.client("sns", region_name=args.region)

    ensure_table(
        dynamodb,
        Config.DYNAMODB_USERS_TABLE,
        key_schema=[{"AttributeName": "email", "KeyType": "HASH"}],
        attr_defs=[{"AttributeName": "email", "AttributeType": "S"}],
    )

    movies_table = ensure_table(
        dynamodb,
        Config.DYNAMODB_MOVIES_TABLE,
        key_schema=[{"AttributeName": "movie_id", "KeyType": "HASH"}],
        attr_defs=[{"AttributeName": "movie_id", "AttributeType": "S"}],
    )

    ensure_table(
        dynamodb,
        Config.DYNAMODB_BOOKINGS_TABLE,
        key_schema=[{"AttributeName": "booking_id", "KeyType": "HASH"}],
        attr_defs=[
            {"AttributeName": "booking_id", "AttributeType": "S"},
            {"AttributeName": "user_email", "AttributeType": "S"},
        ],
        gsis=[
            {
                "IndexName": "user_email-index",
                "KeySchema": [{"AttributeName": "user_email", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
    )

    seed_movies(movies_table, reseed=args.reseed)
    topic_arn = ensure_sns_topic(sns)

    if args.subscribe_email:
        try:
            sns.subscribe(
                TopicArn=topic_arn,
                Protocol="email",
                Endpoint=args.subscribe_email.strip().lower(),
            )
            print(
                f"[OK] Subscription request sent to {args.subscribe_email}. "
                "Please confirm it from your email inbox."
            )
        except ClientError as exc:
            print(f"[WARN] Could not subscribe {args.subscribe_email}: {exc}")

    print("\n--- Add these to your .env file on EC2 ---")
    print("STORAGE_BACKEND=aws")
    print(f"AWS_REGION={args.region}")
    print(f"DYNAMODB_USERS_TABLE={Config.DYNAMODB_USERS_TABLE}")
    print(f"DYNAMODB_MOVIES_TABLE={Config.DYNAMODB_MOVIES_TABLE}")
    print(f"DYNAMODB_BOOKINGS_TABLE={Config.DYNAMODB_BOOKINGS_TABLE}")
    print(f"SNS_TOPIC_ARN={topic_arn}")


if __name__ == "__main__":
    main()
