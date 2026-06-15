# Spring Boot 3 核心特性

## 简介
Spring Boot 3 是基于 Spring Framework 6 构建的现代 Java 框架，要求 JDK 17+。它简化了 Spring 应用的创建和部署过程。

## 核心特性
- **自动配置**：根据类路径自动配置 Bean，减少手动配置
- **起步依赖**：通过 starter 依赖简化 Maven/Gradle 配置
- **内嵌服务器**：内置 Tomcat/Jetty/Undertow，无需外部部署
- **Actuator**：提供生产级监控和管理端点
- **GraalVM 支持**：支持原生镜像编译，启动更快

## 项目结构
```
src/main/java/com/example/
├── Application.java          # 启动类
├── controller/               # 控制器层
├── service/                  # 业务逻辑层
├── repository/               # 数据访问层
├── entity/                   # 实体类
├── config/                   # 配置类
└── exception/                # 异常处理
```

## 常用注解
- `@SpringBootApplication`：启动类注解，包含 @Configuration、@EnableAutoConfiguration、@ComponentScan
- `@RestController`：RESTful 控制器
- `@Service`：业务服务层
- `@Repository`：数据访问层
- `@Entity`：JPA 实体
- `@Autowired`：依赖注入
- `@Value`：配置属性注入
