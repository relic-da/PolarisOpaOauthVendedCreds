#!/bin/sh
set -eu

RUSTFS_URL="${RUSTFS_URL:-http://rustfs:8530}"
ROOT_ACCESS_KEY="${RUSTFS_ROOT_ACCESS_KEY:?}"
ROOT_SECRET_KEY="${RUSTFS_ROOT_SECRET_KEY:?}"
IAM_ACCESS_KEY="${POLARIS_IAM_ACCESS_KEY:?}"
IAM_SECRET_KEY="${POLARIS_IAM_SECRET_KEY:?}"
BUCKET="${POLARIS_BUCKET:-myproject}"
REGION="${RUSTFS_REGION:-us-east-1}"
POLICY_NAME="polaris-vend"

POLICY="{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":[\"s3:*\"],\"Resource\":[\"arn:aws:s3:::${BUCKET}\",\"arn:aws:s3:::${BUCKET}/*\"]},{\"Effect\":\"Allow\",\"Action\":[\"sts:AssumeRole\"],\"Resource\":[\"*\"]}]}"

signed_put() {
  curl -fsS -X PUT \
    --aws-sigv4 "aws:amz:${REGION}:s3" \
    --user "${ROOT_ACCESS_KEY}:${ROOT_SECRET_KEY}" \
    -H "x-amz-content-sha256: UNSIGNED-PAYLOAD" \
    -H "Content-Type: application/json" \
    "$@"
}

signed_put "${RUSTFS_URL}/rustfs/admin/v3/add-canned-policy?name=${POLICY_NAME}" \
  --data "${POLICY}"
echo "Policy ${POLICY_NAME} created"

signed_put "${RUSTFS_URL}/rustfs/admin/v3/add-user?accessKey=${IAM_ACCESS_KEY}" \
  --data "{\"secretKey\":\"${IAM_SECRET_KEY}\",\"status\":\"enabled\"}"
echo "User ${IAM_ACCESS_KEY} created"

signed_put "${RUSTFS_URL}/rustfs/admin/v3/set-user-or-group-policy?policyName=${POLICY_NAME}&userOrGroup=${IAM_ACCESS_KEY}&isGroup=false"
echo "Policy ${POLICY_NAME} attached to ${IAM_ACCESS_KEY}"
