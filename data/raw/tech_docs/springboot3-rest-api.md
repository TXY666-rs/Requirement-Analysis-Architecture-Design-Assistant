# Spring Boot 3 REST API 开发

## 分层架构
Spring Boot 推荐经典的三层架构：

### Controller 层
- 处理 HTTP 请求和响应
- 参数校验和转换
- 调用 Service 层

```java
@RestController
@RequestMapping("/api/users")
public class UserController {
    @Autowired
    private UserService userService;

    @GetMapping("/{id}")
    public Result<User> getUser(@PathVariable Long id) {
        return Result.success(userService.findById(id));
    }
}
```

### Service 层
- 业务逻辑处理
- 事务管理
- 调用 Repository 层

```java
@Service
public class UserServiceImpl implements UserService {
    @Autowired
    private UserRepository userRepository;

    @Override
    @Transactional
    public User findById(Long id) {
        return userRepository.findById(id)
            .orElseThrow(() -> new RuntimeException("用户不存在"));
    }
}
```

### Repository 层
- 数据访问接口
- 继承 JpaRepository 提供 CRUD 操作

```java
@Repository
public interface UserRepository extends JpaRepository<User, Long> {
    Optional<User> findByUsername(String username);
    List<User> findByStatus(Integer status);
}
```

## 统一返回体
```java
@Data
public class Result<T> {
    private int code;
    private String message;
    private T data;

    public static <T> Result<T> success(T data) {
        Result<T> result = new Result<>();
        result.setCode(200);
        result.setMessage("success");
        result.setData(data);
        return result;
    }
}
```
