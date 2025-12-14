# 🚀 CF-DNS


## 🔑 变量说明

| 变量名         | 示例                               | 必填 | 备注                                    |
| -------------- | ---------------------------------- | ---- | --------------------------------------- |
| CF_API_TOKEN   | `cXg0Ni1LblpaO2TixpRNBZ8`          | ✅    | 区域 DNS API 令牌，需要**DNS:编辑**权限 |
| CF_ZONE_ID     | `67fb4868bae747feb87`              | ✅    | 域名区域 ID                             |
| CF_RECORD_NAME | `test.test.com`                    | ✅    | 要做解析的域名                          |
| CF_PROXIED     | `false`或 `true`                   | ❌    | 默认false，不做优选的可以true           |
| TG_BOT_TOKEN   | `12345:AAGS-Wk1oN_IluilwL0R-ARWYA` | ❌    | Bot Token                               |
| TG_CHAT_ID     | `67890`                            | ❌    | Chat ID                                 |
| TG_HOST        | `api.telegram.org`                 | ❌    | 你的反代API                             |


## 🔧部署方法
-  docker-compose.yml（支持 ENV）
   ```yml
   version: '3'
   services:
     cf-dns:
       image: rebelecho/cf-dns
       container_name: cf-dns
       restart: always
       
       environment:
         # --- 必填变量 ---
         CF_API_TOKEN: "`cXg0Ni1LblpaO2TixpRNBZ8`"
         CF_ZONE_ID: "67fb4868bae747feb87"
         CF_RECORD_NAME: "test.test.com"
         
         # ---Telegram 通知（可选） ---
         TG_BOT_TOKEN: "12345:AAGS-Wk1oN_IluilwL0R-ARWYA"
         TG_CHAT_ID: "67890"
         TG_HOST: "api.test.com"
   
       volumes:
         - ./app/IP.txt:/app/IP.txt:ro
         - ./app/ip_updater.py:/app/ip_updater.py:ro
         - ./app/logs:/app/logs
       
   ```
