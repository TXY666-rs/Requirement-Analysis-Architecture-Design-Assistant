# 常见 Spring Boot 报错及解决方案

## 1. NullPointerException (NPE)
**症状：** 空指针异常，最常见的运行时错误

**原因：**
- 未初始化的对象引用
- 数据库查询返回 null 未处理
- 依赖注入失败

**解决方案：**
```java
// 使用 Optional 避免 NPE
Optional<User> user = userRepository.findById(id);
user.orElseThrow(() -> new BusinessException("用户不存在"));

// 使用 Objects.requireNonNull
Objects.requireNonNull(param, "参数不能为空");

// 使用 @NonNull 注解
public void setUser(@NonNull User user) { ... }
```

## 2. 端口占用 (Port already in use)
**症状：** `Web server failed to start. Port 8080 was already in use`

**原因：** 其他进程占用了 8080 端口

**解决方案：**
```bash
# Windows
netstat -ano | findstr :8080
taskkill /PID <进程ID> /F

# Linux/Mac
lsof -i :8080
kill -9 <进程ID>

# 或修改 application.yml
server:
  port: 8081
```

## 3. 依赖冲突 (Dependency Conflict)
**症状：** `NoSuchMethodError`、`ClassNotFoundException`

**原因：** 不同版本的依赖库冲突

**解决方案：**
```bash
# 查看依赖树
mvn dependency:tree

# 排除冲突依赖
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-web</artifactId>
    <exclusions>
        <exclusion>
            <groupId>com.fasterxml.jackson.core</groupId>
            <artifactId>jackson-databind</artifactId>
        </exclusion>
    </exclusions>
</dependency>

# 统一版本管理
<properties>
    <jackson.version>2.15.0</jackson.version>
</properties>
```

## 4. 数据库连接失败
**症状：** `Cannot determine embedded database driver class`

**原因：** 数据库配置错误或数据库服务未启动

**解决方案：**
```yaml
spring:
  datasource:
    url: jdbc:mysql://localhost:3306/dbname?useSSL=false&serverTimezone=UTC
    username: root
    password: password
    driver-class-name: com.mysql.cj.jdbc.Driver
  jpa:
    hibernate:
      ddl-auto: update
    show-sql: true
```

## 5. 跨域问题 (CORS)
**症状：** 前端请求被拦截，控制台显示 CORS 错误

**解决方案：**
```java
@Configuration
public class CorsConfig implements WebMvcConfigurer {
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/api/**")
            .allowedOrigins("http://localhost:5173")
            .allowedMethods("GET", "POST", "PUT", "DELETE")
            .allowedHeaders("*")
            .allowCredentials(true);
    }
}
```
