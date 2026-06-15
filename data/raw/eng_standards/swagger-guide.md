# Swagger/OpenAPI 3 注解规范

## 简介
使用 springdoc-openapi 自动生成 API 文档，无需手动维护。

## 依赖配置
```xml
<dependency>
    <groupId>org.springdoc</groupId>
    <artifactId>springdoc-openapi-starter-webmvc-ui</artifactId>
    <version>2.3.0</version>
</dependency>
```

## 常用注解

### @Tag - 控制器标签
```java
@RestController
@RequestMapping("/api/users")
@Tag(name = "用户管理", description = "用户的增删改查接口")
public class UserController {
}
```

### @Operation - 接口描述
```java
@GetMapping("/{id}")
@Operation(summary = "根据ID查询用户", description = "通过用户ID获取用户详细信息")
public Result<User> getById(@PathVariable Long id) {
}
```

### @Parameter - 参数描述
```java
@GetMapping
@Operation(summary = "分页查询用户")
public Result<Page<User>> list(
    @Parameter(description = "页码", example = "0")
    @RequestParam(defaultValue = "0") int page,
    @Parameter(description = "每页数量", example = "10")
    @RequestParam(defaultValue = "10") int size) {
}
```

### @Schema - 模型描述
```java
@Data
@Schema(description = "用户实体")
public class User {
    @Schema(description = "用户ID", example = "1")
    private Long id;

    @Schema(description = "用户名", example = "张三", required = true)
    private String username;

    @Schema(description = "邮箱", example = "zhangsan@example.com")
    private String email;

    @Schema(description = "创建时间")
    private LocalDateTime createdAt;
}
```

### @ApiResponse - 响应描述
```java
@PostMapping
@Operation(summary = "创建用户")
@ApiResponses({
    @ApiResponse(responseCode = "200", description = "创建成功"),
    @ApiResponse(responseCode = "400", description = "参数错误"),
    @ApiResponse(responseCode = "500", description = "服务器内部错误")
})
public Result<User> create(@Valid @RequestBody User user) {
}
```

## 配置类
```java
@Configuration
public class OpenApiConfig {
    @Bean
    public OpenAPI customOpenAPI() {
        return new OpenAPI()
            .info(new Info()
                .title("项目 API 文档")
                .version("1.0.0")
                .description("项目接口文档")
                .contact(new Contact()
                    .name("开发团队")
                    .email("dev@example.com")));
    }
}
```

## 访问地址
- Swagger UI: http://localhost:8080/swagger-ui.html
- OpenAPI JSON: http://localhost:8080/v3/api-docs
