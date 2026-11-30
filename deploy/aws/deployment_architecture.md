# AWS Deployment Architecture

## 1. Architecture Topology

```
+-----------------------------------------------------------------------------------+
| AWS Cloud (VPC)                                                                   |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | Amazon EC2 Instance (Linux / Ubuntu)                                        |  |
|  |                                                                             |  |
|  |  +---------------------+      +---------------------+                       |  |
|  |  | Platform Interface  | ---> | Runtime Core        |                       |  |
|  |  | (Telegram / Discord)|      | (In-Memory Tasks)   |                       |  |
|  |  +---------------------+      +---------------------+                       |  |
|  |            ^                             |                                  |  |
|  |            |                             v                                  |  |
|  |            |                  +---------------------+                       |  |
|  |            |                  | Research Engine     |                       |  |
|  |            |                  | (Obscura/Playwright)|                       |  |
|  |            |                  +---------------------+                       |  |
|  +------------|-----------------------------|----------------------------------+  |
+---------------|-----------------------------|-------------------------------------+
                | Outbound HTTPS              | Outbound HTTPS
                v                             v
     +--------------------+        +--------------------+
     | Telegram Bot API   |        | Google Gemini API  |
     | (Long Polling)     |        | (Gemma 4 26B A4B)  |
     +--------------------+        +--------------------+
```

## 2. Component Specifications

### Compute: Amazon EC2
- **Instance Type:** General purpose (e.g., `t3.medium` or `t3.large`) providing sufficient RAM and vCPU for concurrent browser automation and async request handling.
- **Operating System:** Ubuntu 22.04 LTS / 24.04 LTS.
- **Process Management:** `systemd` unit managing the Python application process with automatic restart.
- **Browser Dependencies:** Obscura binary installed to `/usr/local/bin/obscura` and/or Playwright system libraries.

### Network & Security
- **Outbound Connectivity:** Standard NAT Gateway or Internet Gateway to allow outbound HTTPS (port 443) to:
  - `api.telegram.org` (Telegram Bot API)
  - `generativelanguage.googleapis.com` (Google Gemini API / Gemma 4)
  - Target research website endpoints
- **Inbound Rules:** None required for polling operation. All traffic is initiated outbound from the EC2 instance.

### Storage & Persistence
- **Root Volume (EBS):** Standard gp3 EBS root volume for OS and application files only.
- **No Data Volumes:** No additional EBS, EFS, S3, or database services.
- **Temporary Space:** RAM-backed `/tmp` or ephemeral directory cleaned up immediately after each research run.
