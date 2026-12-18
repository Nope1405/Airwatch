-- Chạy một lần khi volume PostgreSQL còn trống. POSTGRES_DB (airwatch_dwh) do image tự tạo;
-- các database còn lại tạo ở đây, cùng chủ sở hữu là POSTGRES_USER.
CREATE DATABASE airwatch_app;
CREATE DATABASE airwatch_test;
CREATE DATABASE airflow;
CREATE DATABASE metabase;
