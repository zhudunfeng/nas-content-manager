#!/bin/sh
# 首次初始化专属应用角色，口令由服务器私密环境文件提供。
set -eu
# 在官方Postgres初始化阶段通过psql变量安全传入口令。
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=app_password="$N8N_DB_PASSWORD" <<'EOSQL'
-- 应用账户没有超级用户、建库或建角色权限。
CREATE ROLE n8n LOGIN PASSWORD :'app_password';
-- 将专属业务库交给应用角色以执行后续迁移。
ALTER DATABASE n8n OWNER TO n8n;
-- 允许应用在自己的public schema中创建表和索引。
GRANT ALL ON SCHEMA public TO n8n;
EOSQL
