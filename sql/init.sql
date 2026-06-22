DROP TABLE IF EXISTS analysis_history;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL COMMENT 'werkzeug 哈希密码，非明文',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 加分项：分析历史记录表，关联用户
CREATE TABLE analysis_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    filename VARCHAR(255) NOT NULL COMMENT '上传的文件名',
    file_size BIGINT DEFAULT 0 COMMENT '文件大小(字节)',
    row_count INT DEFAULT 0 COMMENT '数据行数',
    col_count INT DEFAULT 0 COMMENT '数据列数',
    action VARCHAR(50) NOT NULL COMMENT '操作类型: upload/clean/filter/cluster/export',
    details TEXT COMMENT '操作详情(JSON)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_id (user_id),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='分析历史记录';
