# 项目 README 模板

## 标准 README 结构

```markdown
# 项目名称

简短的项目描述（1-2句话）

## 功能特性

- 功能1：描述
- 功能2：描述
- 功能3：描述

## 技术栈

- **后端：** Spring Boot 3.x, JDK 17, Spring Data JPA, MySQL 8.0
- **前端：** Vue 3, Element Plus, Axios, Vite
- **构建工具：** Maven 3.8+
- **其他：** Swagger/OpenAPI 3, Lombok

## 快速启动

### 环境要求

- JDK 17+
- Node.js 18+
- MySQL 8.0+
- Maven 3.8+

### 后端启动

1. 创建数据库
```sql
CREATE DATABASE dbname DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

2. 修改配置
```yaml
# src/main/resources/application.yml
spring:
  datasource:
    url: jdbc:mysql://localhost:3306/dbname
    username: your_username
    password: your_password
```

3. 运行项目
```bash
mvn spring-boot:run
```

### 前端启动

```bash
cd frontend
npm install
npm run dev
```

## 目录结构

```
project/
├── src/
│   ├── main/
│   │   ├── java/com/example/
│   │   │   ├── controller/    # 控制器
│   │   │   ├── service/       # 业务逻辑
│   │   │   ├── repository/    # 数据访问
│   │   │   ├── entity/        # 实体类
│   │   │   └── config/        # 配置类
│   │   └── resources/
│   │       └── application.yml
│   └── test/                  # 测试代码
├── frontend/                  # 前端项目
├── pom.xml
└── README.md
```

## API 文档

启动后端后访问：http://localhost:8080/swagger-ui.html

## 部署说明

### Docker 部署
```bash
docker-compose up -d
```

### 手动部署
```bash
# 后端
mvn clean package
java -jar target/xxx.jar

# 前端
npm run build
# 将 dist 目录部署到 Nginx
```

## 常见问题

**Q: 启动报端口占用？**
A: 修改 `application.yml` 中的 `server.port` 或关闭占用 8080 端口的进程

**Q: 数据库连接失败？**
A: 检查 MySQL 服务是否启动，用户名密码是否正确

## 许可证

MIT License
```
