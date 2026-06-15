# Spring Boot 通用 CRUD 模板

## Entity 模板
```java
@Entity
@Table(name = "t_entity")
@Data
public class EntityName {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private String name;

    @Column(name = "created_at")
    private LocalDateTime createdAt;

    @Column(name = "updated_at")
    private LocalDateTime updatedAt;

    @PrePersist
    protected void onCreate() {
        createdAt = LocalDateTime.now();
        updatedAt = LocalDateTime.now();
    }

    @PreUpdate
    protected void onUpdate() {
        updatedAt = LocalDateTime.now();
    }
}
```

## Repository 模板
```java
@Repository
public interface EntityNameRepository extends JpaRepository<EntityName, Long>, JpaSpecificationExecutor<EntityName> {
    Optional<EntityName> findByName(String name);
}
```

## Service 接口模板
```java
public interface EntityNameService {
    Page<EntityName> findAll(Pageable pageable);
    EntityName findById(Long id);
    EntityName create(EntityName entity);
    EntityName update(Long id, EntityName entity);
    void delete(Long id);
}
```

## ServiceImpl 模板
```java
@Service
@Slf4j
public class EntityNameServiceImpl implements EntityNameService {

    @Autowired
    private EntityNameRepository repository;

    @Override
    public Page<EntityName> findAll(Pageable pageable) {
        return repository.findAll(pageable);
    }

    @Override
    public EntityName findById(Long id) {
        return repository.findById(id)
            .orElseThrow(() -> new BusinessException("实体不存在: " + id));
    }

    @Override
    @Transactional
    public EntityName create(EntityName entity) {
        return repository.save(entity);
    }

    @Override
    @Transactional
    public EntityName update(Long id, EntityName entity) {
        EntityName existing = findById(id);
        // 复制属性
        BeanUtils.copyProperties(entity, existing, "id", "createdAt");
        return repository.save(existing);
    }

    @Override
    @Transactional
    public void delete(Long id) {
        repository.deleteById(id);
    }
}
```

## Controller 模板
```java
@RestController
@RequestMapping("/api/entities")
@Tag(name = "实体管理", description = "实体 CRUD 接口")
public class EntityNameController {

    @Autowired
    private EntityNameService service;

    @GetMapping
    @Operation(summary = "分页查询")
    public Result<Page<EntityName>> list(
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "10") int size) {
        return Result.success(service.findAll(PageRequest.of(page, size)));
    }

    @GetMapping("/{id}")
    @Operation(summary = "根据ID查询")
    public Result<EntityName> getById(@PathVariable Long id) {
        return Result.success(service.findById(id));
    }

    @PostMapping
    @Operation(summary = "创建")
    public Result<EntityName> create(@Valid @RequestBody EntityName entity) {
        return Result.success(service.create(entity));
    }

    @PutMapping("/{id}")
    @Operation(summary = "更新")
    public Result<EntityName> update(@PathVariable Long id, @Valid @RequestBody EntityName entity) {
        return Result.success(service.update(id, entity));
    }

    @DeleteMapping("/{id}")
    @Operation(summary = "删除")
    public Result<Void> delete(@PathVariable Long id) {
        service.delete(id);
        return Result.success(null);
    }
}
```
