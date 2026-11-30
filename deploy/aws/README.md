# AWS Deployment Guide (Opportunity Scout)

## Overview

This directory provides architectural blueprints and documentation for hosting Opportunity Scout on Amazon Web Services (AWS).

## Deployment Policy & Constraints

- **Compute Only:** AWS is utilized strictly for virtual machine compute (Amazon EC2) to host the application process, browser engine, and background workers.
- **No Storage Provisioning:** Do NOT provision Amazon RDS, DynamoDB, ElastiCache, S3 buckets, or EFS volumes. Opportunity Scout is a fully stateless application.
- **External AI Integration:** Google Gemma 4 (26B A4B) is accessed via HTTPS calls to the Google Gemini API (Google AI Studio). No model weights are downloaded or hosted on EC2.
- **Bot Communication:** The Telegram bot initially connects via long polling over outbound HTTPS.
- **Zero Inbound Port Exposure:** Since polling requires outbound HTTPS connections only, no inbound public ports need to be opened in the security group.
