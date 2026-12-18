-- =====================================================================
--  AI 短剧创作平台 - 数据库建表脚本 v2
--  MySQL 8.0+ / InnoDB / utf8mb4
--
--  v2 变更（按 D1~D5 决策落地）：
--    D1 微信 Native 下单   → orders 增加 trade_type / qrcode_expires_at / notify_count
--    D2 人工定价 + 多维公式 → model_pricing 重构为「基础单价 × 维度系数 + 加项」
--                             新增 model_pricing_history（改价留痕）
--    D3 画布两级结构        → canvases 补 name/cover/sort_order/is_deleted
--                             新增 canvas_node_types（节点类型由后端下发）
--    D4 预留团队空间        → 新增 spaces / space_members（预留，一期不启用）
--                             所有业务表增加 space_id（默认 0 = 个人空间）
--    D5 运营后台            → 新增 admin_users / user_credit_limits /
--                             site_documents / user_doc_consents /
--                             content_reports / refunds / reconcile_snapshots
--    其他                   → 新增 model_channels（混合来源主备通道）
--                             credit_ledger 补 project_type / project_id
--                             tasks 幂等键改为 (user_id, idempotency_key)
--
--  约定：
--    * 主键 BIGINT UNSIGNED AUTO_INCREMENT
--    * 金额统一用「分」(INT/BIGINT)，积分用 BIGINT
--    * 时间统一 DATETIME(3)，由应用层写入（避免时区问题）
--    * 软删除用 deleted_at / is_deleted
--    * JSON 字段只存不查；需要检索的字段必须提升为独立列
--    * space_id 一期恒为 0（个人空间），二期开团队时无需全表迁移
-- =====================================================================

CREATE DATABASE IF NOT EXISTS `aidrama`
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;
USE `aidrama`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- =====================================================================
-- 零、空间（预留，一期不启用）
-- =====================================================================

CREATE TABLE `spaces` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `owner_user_id` BIGINT UNSIGNED NOT NULL,
  `name`          VARCHAR(64) NOT NULL,
  `status`        TINYINT NOT NULL DEFAULT 1,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  `deleted_at`    DATETIME(3) NULL,
  PRIMARY KEY (`id`),
  KEY `idx_owner` (`owner_user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='空间（预留，二期启用）';

CREATE TABLE `space_members` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`   BIGINT UNSIGNED NOT NULL,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `role`       VARCHAR(20) NOT NULL DEFAULT 'member' COMMENT 'owner/admin/member',
  `status`     TINYINT NOT NULL DEFAULT 1,
  `invited_by` BIGINT UNSIGNED NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_space_user` (`space_id`, `user_id`),
  KEY `idx_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='空间成员（预留，二期启用）';

-- =====================================================================
-- 一、用户与鉴权
-- =====================================================================

CREATE TABLE `users` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `phone`         VARCHAR(20)  NULL COMMENT '手机号（主登录方式）',
  `wechat_openid` VARCHAR(64)  NULL COMMENT '微信 openid',
  `nickname`      VARCHAR(64)  NOT NULL DEFAULT '',
  `avatar_url`    VARCHAR(512) NULL,
  `status`        TINYINT      NOT NULL DEFAULT 1 COMMENT '1=正常 0=封禁',
  `inviter_id`    BIGINT UNSIGNED NULL COMMENT '邀请人',
  `register_ip`   VARCHAR(45)  NULL,
  `last_login_at` DATETIME(3)  NULL,
  `created_at`    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  `deleted_at`    DATETIME(3)  NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phone` (`phone`),
  UNIQUE KEY `uk_wechat_openid` (`wechat_openid`),
  KEY `idx_inviter` (`inviter_id`),
  KEY `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户主表';

CREATE TABLE `user_auth_identities` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`       BIGINT UNSIGNED NOT NULL,
  `identity_type` VARCHAR(20)  NOT NULL COMMENT 'phone / wechat / password',
  `identity_value` VARCHAR(128) NOT NULL,
  `password_hash` VARCHAR(255) NULL,
  `created_at`    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_type_value` (`identity_type`, `identity_value`),
  KEY `idx_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='登录方式绑定';

CREATE TABLE `sms_codes` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `phone`      VARCHAR(20) NOT NULL,
  `code`       VARCHAR(10) NOT NULL,
  `scene`      VARCHAR(20) NOT NULL COMMENT 'login / bind / reset',
  `ip`         VARCHAR(45) NULL,
  `expires_at` DATETIME(3) NOT NULL,
  `used_at`    DATETIME(3) NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_phone_scene_time` (`phone`, `scene`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='短信验证码';

CREATE TABLE `refresh_tokens` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `token_hash` CHAR(64)   NOT NULL,
  `device`     VARCHAR(128) NULL,
  `ip`         VARCHAR(45)  NULL,
  `expires_at` DATETIME(3) NOT NULL,
  `revoked_at` DATETIME(3) NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_token_hash` (`token_hash`),
  KEY `idx_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='刷新令牌';

CREATE TABLE `user_profiles` (
  `user_id`        BIGINT UNSIGNED NOT NULL,
  `alipay_name`    VARCHAR(64)  NULL COMMENT '提现收款真实姓名（二期返佣）',
  `alipay_account` VARCHAR(64)  NULL COMMENT '提现支付宝账号（二期返佣）',
  `invite_code`    VARCHAR(16)  NULL COMMENT '我的推荐码',
  `extra`          JSON         NULL,
  `updated_at`     DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uk_invite_code` (`invite_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户扩展资料';

-- 合规：协议版本与用户同意留痕
CREATE TABLE `site_documents` (
  `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `doc_type`     VARCHAR(32) NOT NULL COMMENT 'user_agreement/privacy_policy/member_agreement',
  `version`      VARCHAR(32) NOT NULL,
  `title`        VARCHAR(128) NOT NULL,
  `content_url`  VARCHAR(1024) NULL COMMENT '协议正文（对象存储或外链）',
  `content_md`   LONGTEXT NULL,
  `is_current`   TINYINT NOT NULL DEFAULT 1,
  `published_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `created_at`   DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_type_version` (`doc_type`, `version`),
  KEY `idx_type_current` (`doc_type`, `is_current`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='站点协议文档';

CREATE TABLE `user_doc_consents` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `doc_id`     BIGINT UNSIGNED NOT NULL,
  `doc_type`   VARCHAR(32) NOT NULL,
  `version`    VARCHAR(32) NOT NULL,
  `ip`         VARCHAR(45) NULL,
  `ua`         VARCHAR(255) NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_doc` (`user_id`, `doc_id`),
  KEY `idx_user_time` (`user_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户协议同意留痕（应对监管核查）';

-- =====================================================================
-- 二、积分与支付
-- =====================================================================

CREATE TABLE `credit_accounts` (
  `user_id`         BIGINT UNSIGNED NOT NULL,
  `space_id`        BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `available_points` BIGINT NOT NULL DEFAULT 0 COMMENT '可用积分',
  `frozen_points`   BIGINT NOT NULL DEFAULT 0 COMMENT '冻结中（任务预扣）',
  `total_granted`   BIGINT NOT NULL DEFAULT 0,
  `total_consumed`  BIGINT NOT NULL DEFAULT 0,
  `version`         BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '乐观锁版本号',
  `updated_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  -- D4：主键含 space_id，二期开团队时一个用户可在多个空间各有独立账户，无需改主键
  PRIMARY KEY (`space_id`, `user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分账户（汇总，权威值为 credit_grants 汇总）';

CREATE TABLE `credit_grants` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`         BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`          BIGINT UNSIGNED NOT NULL,
  `source_type`      VARCHAR(20) NOT NULL COMMENT 'gift=赠送 subscribe=订阅 purchase=充值',
  `source_id`        BIGINT UNSIGNED NULL COMMENT '订单ID / 活动ID',
  `granted_points`   BIGINT NOT NULL,
  `remaining_points` BIGINT NOT NULL,
  `granted_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `expires_at`       DATETIME(3) NULL COMMENT 'NULL=永不过期',
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_type_expire` (`space_id`, `user_id`, `source_type`, `expires_at`),
  KEY `idx_expire` (`expires_at`, `remaining_points`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分批次（扣减按批次：赠送→订阅→充值，同类先到期先扣）';

CREATE TABLE `credit_ledger` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`      BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`       BIGINT UNSIGNED NOT NULL,
  `change_type`   VARCHAR(20) NOT NULL COMMENT 'grant/consume/refund/expire/freeze/unfreeze/adjust',
  `points`        BIGINT NOT NULL COMMENT '正=增加 负=减少',
  `balance_after` BIGINT NOT NULL COMMENT '变动后可用余额',
  `grant_id`      BIGINT UNSIGNED NULL,
  `order_id`      BIGINT UNSIGNED NULL,
  `task_id`       BIGINT UNSIGNED NULL,
  -- 项目维度：支持「这个短剧项目一共花了多少积分」
  `project_type`  VARCHAR(24) NULL COMMENT 'canvas/redraw/drama/image_studio/video_studio',
  `project_id`    BIGINT UNSIGNED NULL,
  `canvas_id`     BIGINT UNSIGNED NULL COMMENT '画布ID（画布项目下多画布）',
  `remark`        VARCHAR(255) NULL,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_time` (`space_id`, `user_id`, `created_at`),
  KEY `idx_user_project` (`user_id`, `project_type`, `project_id`, `created_at`),
  KEY `idx_user_type_time` (`user_id`, `change_type`, `created_at`),
  KEY `idx_task` (`task_id`),
  KEY `idx_order` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分流水（只追加，不可修改；修正走反向流水）';

CREATE TABLE `credit_freezes` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`       BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`        BIGINT UNSIGNED NOT NULL,
  `task_id`        BIGINT UNSIGNED NOT NULL,
  `frozen_points`  BIGINT NOT NULL,
  `settled_points` BIGINT NOT NULL DEFAULT 0,
  `status`         VARCHAR(16) NOT NULL DEFAULT 'frozen' COMMENT 'frozen/settled/released',
  `detail`         JSON NULL COMMENT '各批次冻结明细 [{grant_id, points}]',
  `expires_at`     DATETIME(3) NULL COMMENT '超时自动释放',
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_task` (`task_id`),
  KEY `idx_user_status` (`user_id`, `status`),
  KEY `idx_status_expire` (`status`, `expires_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分冻结（任务预扣）';

CREATE TABLE `products` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `product_code`        VARCHAR(64) NOT NULL COMMENT '如 creator_standard_yearly',
  `type`                VARCHAR(20) NOT NULL COMMENT 'subscription / credit_pack',
  `tier_key`            VARCHAR(32) NULL COMMENT 'standard/starter/plus/premium/ultimate',
  `name`                VARCHAR(64) NOT NULL,
  `billing_cycle`       VARCHAR(16) NULL COMMENT 'monthly/quarterly/yearly',
  `price_fen`           INT NOT NULL,
  `original_price_fen`  INT NOT NULL DEFAULT 0,
  `credits`             BIGINT NOT NULL COMMENT '发放积分',
  `credits_per_month`   BIGINT NULL,
  `features`            JSON NULL COMMENT '权益文案数组 [{label,type}]',
  `is_highlight`        TINYINT NOT NULL DEFAULT 0,
  `sort_order`          INT NOT NULL DEFAULT 0,
  `status`              TINYINT NOT NULL DEFAULT 1,
  `created_at`          DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`          DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_product_code` (`product_code`),
  KEY `idx_type_cycle_sort` (`type`, `billing_cycle`, `sort_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='商品（套餐/积分包）';

CREATE TABLE `orders` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `order_no`         VARCHAR(40) NOT NULL COMMENT '同时作为微信 out_trade_no / 支付宝 out_trade_no',
  `space_id`         BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`          BIGINT UNSIGNED NOT NULL,
  `product_code`     VARCHAR(64) NOT NULL,
  `product_snapshot` JSON NOT NULL COMMENT '下单时商品快照',
  `order_type`       VARCHAR(20) NOT NULL COMMENT 'subscribe / credit_pack',
  `amount_fen`       INT NOT NULL,
  `pay_channel`      VARCHAR(16) NULL COMMENT 'wechat / alipay',
  -- D1：Native 扫码下单
  `trade_type`       VARCHAR(16) NULL COMMENT 'NATIVE / FACE_TO_FACE / JSAPI',
  `prepay_id`        VARCHAR(128) NULL,
  `qrcode_url`       VARCHAR(1024) NULL COMMENT '微信 code_url 或支付宝 qr_code',
  `qrcode_expires_at` DATETIME(3) NULL COMMENT '二维码失效时间（微信 2h，支付宝可刷新）',
  `notify_count`     INT NOT NULL DEFAULT 0 COMMENT '收到回调次数（排查重复通知）',
  `status`           VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/paid/closed/refunding/refunded',
  `expires_at`       DATETIME(3) NOT NULL COMMENT '订单未支付关闭时间',
  `paid_at`          DATETIME(3) NULL,
  `closed_at`        DATETIME(3) NULL,
  `client_ip`        VARCHAR(45) NULL,
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_order_no` (`order_no`),
  KEY `idx_user_status` (`space_id`, `user_id`, `status`),
  KEY `idx_status_expire` (`status`, `expires_at`),
  KEY `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订单';

CREATE TABLE `order_payments` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `order_id`       BIGINT UNSIGNED NOT NULL,
  `order_no`       VARCHAR(40) NOT NULL,
  `channel`        VARCHAR(16) NOT NULL,
  `transaction_id` VARCHAR(64) NOT NULL COMMENT '渠道交易号',
  `amount_fen`     INT NOT NULL,
  `raw_payload`    JSON NULL,
  `paid_at`        DATETIME(3) NOT NULL,
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_channel_txn` (`channel`, `transaction_id`),
  KEY `idx_order` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='支付流水（幂等键，防重复发积分）';

CREATE TABLE `subscriptions` (
  `id`                    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`              BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`               BIGINT UNSIGNED NOT NULL,
  `product_code`          VARCHAR(64) NOT NULL,
  `tier_key`              VARCHAR(32) NULL,
  `billing_cycle`         VARCHAR(16) NOT NULL,
  `status`                VARCHAR(16) NOT NULL DEFAULT 'active' COMMENT 'active/canceled/expired',
  `current_period_start`  DATETIME(3) NOT NULL,
  `current_period_end`    DATETIME(3) NOT NULL,
  `cancel_at_period_end`  TINYINT NOT NULL DEFAULT 0,
  `source_order_id`       BIGINT UNSIGNED NULL,
  `created_at`            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_status` (`space_id`, `user_id`, `status`),
  KEY `idx_period_end` (`current_period_end`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订阅';

CREATE TABLE `payment_notifications` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `channel`        VARCHAR(16) NOT NULL,
  `transaction_id` VARCHAR(64) NOT NULL,
  `order_no`       VARCHAR(40) NULL,
  `verify_result`  TINYINT NOT NULL DEFAULT 0 COMMENT '1=验签通过',
  `raw`            JSON NULL,
  `processed_at`   DATETIME(3) NULL,
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_channel_txn` (`channel`, `transaction_id`),
  KEY `idx_order_no` (`order_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='支付回调原始记录';

CREATE TABLE `refunds` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `order_id`        BIGINT UNSIGNED NOT NULL,
  `order_no`        VARCHAR(40) NOT NULL,
  `channel`         VARCHAR(16) NOT NULL,
  `channel_refund_no` VARCHAR(64) NULL,
  `amount_fen`      INT NOT NULL,
  `reason`          VARCHAR(255) NULL,
  `status`          VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/processing/succeeded/failed',
  `points_reversed` BIGINT NOT NULL DEFAULT 0 COMMENT '已扣回的积分',
  `operator_id`     BIGINT UNSIGNED NULL COMMENT '后台操作人',
  `raw`             JSON NULL,
  `created_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_order` (`order_id`),
  KEY `idx_status` (`status`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='退款（D5 后台）';

-- =====================================================================
-- 三、模型、计价与任务
-- =====================================================================

CREATE TABLE `model_providers` (
  `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `provider_key` VARCHAR(32) NOT NULL COMMENT 'ark/openai/google/minimax/kling/dashscope/aggregator',
  `name`         VARCHAR(64) NOT NULL,
  `type`         VARCHAR(16) NOT NULL DEFAULT 'official' COMMENT 'official / aggregator',
  `base_url`     VARCHAR(255) NULL,
  `config`       JSON NULL COMMENT '超时、重试、限流、熔断阈值等',
  `priority`     INT NOT NULL DEFAULT 100 COMMENT '越小越优先',
  `status`       TINYINT NOT NULL DEFAULT 1,
  `created_at`   DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`   DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_provider_key` (`provider_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模型供应商';

CREATE TABLE `models` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `model_key`     VARCHAR(64) NOT NULL,
  `provider_id`   BIGINT UNSIGNED NOT NULL COMMENT '默认主通道',
  `capability`    VARCHAR(32) NOT NULL COMMENT 'text_to_image/image_to_image/text_to_video/image_to_video/video_understanding/llm/tts/music/video_enhance/subtitle_erase',
  `display_name`  VARCHAR(64) NOT NULL,
  `description`   VARCHAR(255) NULL,
  `capabilities`  JSON NULL COMMENT 'max_images/size_options/quality_options/durations/supports_audio/prompt_max...',
  `scenes`        JSON NULL COMMENT '可用场景 ["image_studio","canvas","drama"]',
  `is_visible`    TINYINT NOT NULL DEFAULT 1,
  `sort_order`    INT NOT NULL DEFAULT 0,
  `status`        TINYINT NOT NULL DEFAULT 1,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_model_key` (`model_key`),
  KEY `idx_capability_visible` (`capability`, `is_visible`, `sort_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模型注册表（运营可配）';

-- 混合来源：一个模型可挂多条通道（官方直连主通道 + 聚合平台备通道）
CREATE TABLE `model_channels` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `model_id`            BIGINT UNSIGNED NOT NULL,
  `provider_id`         BIGINT UNSIGNED NOT NULL,
  `channel_type`        VARCHAR(16) NOT NULL DEFAULT 'official' COMMENT 'official / aggregator',
  `provider_model_name` VARCHAR(128) NOT NULL COMMENT '供应商侧的模型标识',
  `priority`            INT NOT NULL DEFAULT 100 COMMENT '越小越优先',
  `weight`              INT NOT NULL DEFAULT 100 COMMENT '同优先级内权重',
  `config`              JSON NULL COMMENT '该通道特有参数映射',
  `status`              TINYINT NOT NULL DEFAULT 1,
  `created_at`          DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`          DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_model_provider` (`model_id`, `provider_id`),
  KEY `idx_model_priority` (`model_id`, `status`, `priority`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模型通道（主备/多来源）';

CREATE TABLE `model_pricing` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `model_id`       BIGINT UNSIGNED NOT NULL,
  `billing_mode`   VARCHAR(20) NOT NULL COMMENT 'per_image/per_second/per_token/per_task/per_megapixel/per_char/per_minute',
  `unit_points`    BIGINT NOT NULL COMMENT '基础单价（积分），乘以 formula.quantity',
  `min_points`     BIGINT NOT NULL DEFAULT 1 COMMENT '单次最低积分',
  `max_points`     BIGINT NULL COMMENT '单次封顶积分（防天价）',
  `rounding`       VARCHAR(12) NOT NULL DEFAULT 'ceil' COMMENT 'ceil/round/floor',
  -- D2：人工定价的多维公式，结构见 db/README 或接口契约 §计价
  -- {
  --   "quantity": "duration",                       乘以 unit_points 的入参名
  --   "factors": { "resolution": {"480P":0.6,...},  乘法系数（按入参取值查表）
  --                "has_audio": {"true":1.15,"false":1.0} },
  --   "addons": { "reference_image_count": {"from":1,"unit_points":2} },  加法项
  --   "default_factor": 1.0
  -- }
  `formula`        JSON NULL,
  `cost_fen`       BIGINT NOT NULL DEFAULT 0 COMMENT '供应商成本（分），仅用于毛利核算',
  `cost_formula`   JSON NULL COMMENT '成本侧同构公式（分）',
  `effective_from` DATETIME(3) NULL,
  `effective_to`   DATETIME(3) NULL,
  `status`         TINYINT NOT NULL DEFAULT 1,
  `updated_by`     BIGINT UNSIGNED NULL,
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_model` (`model_id`, `status`, `effective_from`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模型计价规则（人工定价，运营后台可改）';

CREATE TABLE `model_pricing_history` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `pricing_id`  BIGINT UNSIGNED NOT NULL,
  `model_id`    BIGINT UNSIGNED NOT NULL,
  `before`      JSON NOT NULL COMMENT '变更前快照',
  `after`       JSON NOT NULL COMMENT '变更后快照',
  `operator_id` BIGINT UNSIGNED NULL,
  `reason`      VARCHAR(255) NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_pricing_time` (`pricing_id`, `created_at`),
  KEY `idx_model_time` (`model_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='计价变更留痕（D5 后台审计）';

CREATE TABLE `tasks` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `task_no`          VARCHAR(40) NOT NULL COMMENT '对外任务号',
  `space_id`         BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`          BIGINT UNSIGNED NOT NULL,
  `biz_type`         VARCHAR(24) NOT NULL COMMENT 'image/video/audio/llm/canvas/redraw/drama',
  `biz_id`           BIGINT UNSIGNED NULL COMMENT '关联业务对象ID',
  `project_type`     VARCHAR(24) NULL,
  `project_id`       BIGINT UNSIGNED NULL,
  `capability`       VARCHAR(32) NOT NULL,
  `model_id`         BIGINT UNSIGNED NULL,
  `channel_id`       BIGINT UNSIGNED NULL COMMENT '实际命中的通道',
  `provider_id`      BIGINT UNSIGNED NULL,
  `provider_task_id` VARCHAR(128) NULL,
  `params`           JSON NULL,
  `result`           JSON NULL,
  `status`           VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/running/succeeded/failed/canceled/timeout',
  `error_code`       VARCHAR(32) NULL,
  `error_msg`        VARCHAR(512) NULL,
  `estimated_points` BIGINT NOT NULL DEFAULT 0,
  `actual_points`    BIGINT NOT NULL DEFAULT 0,
  `cost_fen`         BIGINT NOT NULL DEFAULT 0 COMMENT '供应商实际成本（分）',
  `freeze_id`        BIGINT UNSIGNED NULL,
  `idempotency_key`  VARCHAR(128) NULL,
  `retry_count`      INT NOT NULL DEFAULT 0,
  `started_at`       DATETIME(3) NULL,
  `finished_at`      DATETIME(3) NULL,
  `deleted_at`       DATETIME(3) NULL COMMENT '记录软删除（生成记录列表用）',
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_task_no` (`task_no`),
  UNIQUE KEY `uk_user_idem` (`user_id`, `idempotency_key`),
  KEY `idx_user_biz_time` (`space_id`, `user_id`, `biz_type`, `created_at`),
  KEY `idx_status_updated` (`status`, `updated_at`),
  KEY `idx_provider_task` (`provider_id`, `provider_task_id`),
  KEY `idx_biz` (`biz_type`, `biz_id`),
  KEY `idx_project` (`project_type`, `project_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='统一异步任务表';

CREATE TABLE `task_events` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `task_id`    BIGINT UNSIGNED NOT NULL,
  `event`      VARCHAR(32) NOT NULL COMMENT 'submitted/polled/webhook/succeeded/failed/refunded/channel_switched',
  `detail`     JSON NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_task` (`task_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='任务事件日志（排查用）';

-- =====================================================================
-- 四、文件与素材
-- =====================================================================

CREATE TABLE `files` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `file_no`       VARCHAR(40) NOT NULL,
  `space_id`      BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`       BIGINT UNSIGNED NOT NULL,
  `purpose`       VARCHAR(32) NOT NULL COMMENT 'reference/source_video/script/avatar/export',
  `original_name` VARCHAR(255) NULL,
  `mime_type`     VARCHAR(64) NULL,
  `size_bytes`    BIGINT NOT NULL DEFAULT 0,
  `storage_key`   VARCHAR(512) NOT NULL,
  `cdn_url`       VARCHAR(1024) NULL,
  `sha256`        CHAR(64) NULL,
  `status`        VARCHAR(16) NOT NULL DEFAULT 'uploading' COMMENT 'uploading/ready/failed/deleted',
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_file_no` (`file_no`),
  KEY `idx_user_purpose` (`space_id`, `user_id`, `purpose`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='上传文件';

CREATE TABLE `asset_folders` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`   BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `parent_id`  BIGINT UNSIGNED NULL,
  `name`       VARCHAR(64) NOT NULL,
  `level`      TINYINT NOT NULL DEFAULT 1 COMMENT '最多3级',
  `path`       VARCHAR(255) NOT NULL DEFAULT '/',
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_parent` (`space_id`, `user_id`, `parent_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='资产文件夹';

CREATE TABLE `assets` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`      BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`       BIGINT UNSIGNED NOT NULL,
  `source`        VARCHAR(16) NOT NULL COMMENT 'generated/uploaded/derived',
  `asset_type`    VARCHAR(16) NOT NULL COMMENT 'image/video/audio/text',
  `task_id`       BIGINT UNSIGNED NULL,
  `file_id`       BIGINT UNSIGNED NULL,
  `name`          VARCHAR(128) NOT NULL DEFAULT '',
  `url`           VARCHAR(1024) NOT NULL,
  `thumbnail_url` VARCHAR(1024) NULL,
  `storage_key`   VARCHAR(512) NULL,
  `duration_ms`   INT NULL,
  `width`         INT NULL,
  `height`        INT NULL,
  `size_bytes`    BIGINT NULL,
  `prompt`        TEXT NULL,
  `model_id`      BIGINT UNSIGNED NULL,
  `params`        JSON NULL,
  `folder_id`     BIGINT UNSIGNED NULL,
  `tags`          JSON NULL,
  `is_deleted`    TINYINT NOT NULL DEFAULT 0,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_type_time` (`space_id`, `user_id`, `asset_type`, `is_deleted`, `created_at`),
  KEY `idx_task` (`task_id`),
  KEY `idx_folder` (`folder_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='素材（生成结果/上传/派生）';

CREATE TABLE `asset_tags` (
  `id`      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id` BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `name`    VARCHAR(32) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_name` (`space_id`, `user_id`, `name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='资产标签';

CREATE TABLE `asset_tag_relations` (
  `asset_id` BIGINT UNSIGNED NOT NULL,
  `tag_id`   BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (`asset_id`, `tag_id`),
  KEY `idx_tag` (`tag_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='资产-标签关联';

-- =====================================================================
-- 五、我的画布（D3：项目 → 多画布 两级）
-- =====================================================================

CREATE TABLE `canvas_projects` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`        BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`         BIGINT UNSIGNED NOT NULL,
  `name`            VARCHAR(64) NOT NULL,
  `description`     VARCHAR(255) NOT NULL DEFAULT '',
  `cover_url`       VARCHAR(1024) NULL,
  `canvas_count`    INT NOT NULL DEFAULT 0 COMMENT '画布数量（冗余）',
  `last_canvas_id`  BIGINT UNSIGNED NULL COMMENT '上次打开的画布',
  `last_edited_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `is_deleted`      TINYINT NOT NULL DEFAULT 0,
  `created_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_edited` (`space_id`, `user_id`, `is_deleted`, `last_edited_at`),
  KEY `idx_user_created` (`space_id`, `user_id`, `is_deleted`, `created_at`),
  KEY `idx_user_name` (`user_id`, `name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='画布项目';

CREATE TABLE `canvases` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`       BIGINT UNSIGNED NOT NULL,
  `space_id`         BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`          BIGINT UNSIGNED NOT NULL,
  `name`             VARCHAR(64) NOT NULL DEFAULT '画布 1',
  `cover_url`        VARCHAR(1024) NULL,
  `sort_order`       INT NOT NULL DEFAULT 0,
  `version`          INT NOT NULL DEFAULT 1 COMMENT '乐观锁',
  `graph`            JSON NOT NULL COMMENT '{nodes:[],edges:[],viewport:{}}',
  `node_count`       INT NOT NULL DEFAULT 0,
  `edge_count`       INT NOT NULL DEFAULT 0,
  `lock_owner`       VARCHAR(64) NULL COMMENT '当前编辑者会话ID',
  `lock_expires_at`  DATETIME(3) NULL,
  `is_deleted`       TINYINT NOT NULL DEFAULT 0,
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_sort` (`project_id`, `is_deleted`, `sort_order`),
  KEY `idx_user` (`space_id`, `user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='画布图数据（一个项目下可多张画布）';

CREATE TABLE `canvas_versions` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `canvas_id`  BIGINT UNSIGNED NOT NULL,
  `version`    INT NOT NULL,
  `graph`      JSON NOT NULL,
  `created_by` BIGINT UNSIGNED NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_canvas_version` (`canvas_id`, `version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='画布版本快照（保留最近30个）';

CREATE TABLE `canvas_node_assets` (
  `id`        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `canvas_id` BIGINT UNSIGNED NOT NULL,
  `node_id`   VARCHAR(64) NOT NULL,
  `asset_id`  BIGINT UNSIGNED NOT NULL,
  `role`      VARCHAR(16) NOT NULL DEFAULT 'output' COMMENT 'output/reference',
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_canvas_node` (`canvas_id`, `node_id`),
  KEY `idx_asset` (`asset_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='画布节点与素材关联（生成历史检索）';

-- 节点类型由后端下发：加新节点不用改前端
CREATE TABLE `canvas_node_types` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `type_key`      VARCHAR(48) NOT NULL COMMENT 'text/image_gen/video_gen/voice/music/upload/image_process/video_process',
  `category`      VARCHAR(24) NOT NULL COMMENT 'input/generate/process/output',
  `display_name`  VARCHAR(64) NOT NULL,
  `icon`          VARCHAR(64) NULL,
  `description`   VARCHAR(255) NULL,
  `capability`    VARCHAR(32) NULL COMMENT '对应模型能力，用于拉模型列表',
  `input_schema`  JSON NULL COMMENT '入参 schema，前端据此渲染表单',
  `output_schema` JSON NULL COMMENT '出参 schema',
  `handles`       JSON NULL COMMENT '端口定义 [{id,type,label,direction,data_type}]',
  `pricing_api`   VARCHAR(64) NULL COMMENT '预估接口，如 credits/video-points',
  `sort_order`    INT NOT NULL DEFAULT 0,
  `status`        TINYINT NOT NULL DEFAULT 1,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_type_key` (`type_key`),
  KEY `idx_category_sort` (`category`, `status`, `sort_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='画布节点类型（后端下发，前端按 schema 渲染）';

-- =====================================================================
-- 六、我的转绘
-- =====================================================================

CREATE TABLE `redraw_projects` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`    BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`     BIGINT UNSIGNED NOT NULL,
  `name`        VARCHAR(64) NOT NULL,
  `cover_url`   VARCHAR(1024) NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'draft' COMMENT 'draft/producing/done',
  `stats`       JSON NULL COMMENT '{episodes,segments,producing,done}',
  `is_deleted`  TINYINT NOT NULL DEFAULT 0,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_time` (`space_id`, `user_id`, `is_deleted`, `updated_at`),
  KEY `idx_user_status` (`user_id`, `status`, `is_deleted`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='转绘项目';

CREATE TABLE `redraw_episodes` (
  `id`                    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`            BIGINT UNSIGNED NOT NULL,
  `space_id`              BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`               BIGINT UNSIGNED NOT NULL,
  `episode_no`            INT NOT NULL,
  `name`                  VARCHAR(64) NOT NULL DEFAULT '',
  `source_video_asset_id` BIGINT UNSIGNED NULL,
  `status`                VARCHAR(24) NOT NULL DEFAULT 'uploaded' COMMENT 'uploaded/extracting/extracted/storyboard/generating/done',
  `extract_status`        VARCHAR(24) NULL COMMENT 'pending/running/succeeded/failed',
  `extract_task_id`       BIGINT UNSIGNED NULL,
  `created_at`            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_no` (`project_id`, `episode_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='转绘剧集';

CREATE TABLE `redraw_assets` (
  `id`                     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`             BIGINT UNSIGNED NOT NULL,
  `episode_id`             BIGINT UNSIGNED NULL COMMENT 'NULL=项目级资产',
  `space_id`               BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`                BIGINT UNSIGNED NOT NULL,
  `asset_type`             VARCHAR(16) NOT NULL COMMENT 'character/prop/scene/frame',
  `name`                   VARCHAR(64) NOT NULL DEFAULT '',
  `description`            VARCHAR(512) NULL,
  `image_asset_id`         BIGINT UNSIGNED NULL COMMENT '原资产图',
  `replace_image_asset_id` BIGINT UNSIGNED NULL COMMENT '替换后图',
  `voice_id`               VARCHAR(64) NULL,
  `status`                 VARCHAR(16) NOT NULL DEFAULT 'extracted' COMMENT 'extracting/extracted/replacing/replaced/failed',
  `meta`                   JSON NULL,
  `created_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_type` (`project_id`, `asset_type`),
  KEY `idx_episode` (`episode_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='转绘资产（角色/道具/场景/截帧）';

CREATE TABLE `redraw_segments` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`        BIGINT UNSIGNED NOT NULL,
  `episode_id`        BIGINT UNSIGNED NOT NULL,
  `space_id`          BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`           BIGINT UNSIGNED NOT NULL,
  `sort_order`        INT NOT NULL DEFAULT 0,
  `source_video_url`  VARCHAR(1024) NULL,
  `start_ms`          INT NULL,
  `end_ms`            INT NULL,
  `prompt`            TEXT NULL,
  `prompt_version`    INT NOT NULL DEFAULT 1,
  `refs`              JSON NULL COMMENT '引用素材 [{asset_id,kind}]',
  `video_settings`    JSON NULL COMMENT '{model_key,resolution,duration,generate_audio,use_source_video}',
  `use_source_video`  TINYINT NOT NULL DEFAULT 1,
  `status`            VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/inferring/ready/generating/done/failed',
  `created_at`        DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`        DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_episode_sort` (`episode_id`, `sort_order`),
  KEY `idx_project_status` (`project_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='转绘分镜（切段）';

CREATE TABLE `redraw_segment_videos` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `segment_id`       BIGINT UNSIGNED NOT NULL,
  `task_id`          BIGINT UNSIGNED NULL,
  `video_asset_id`   BIGINT UNSIGNED NULL,
  `status`           VARCHAR(16) NOT NULL DEFAULT 'pending',
  `is_current`       TINYINT NOT NULL DEFAULT 0,
  `meta`             JSON NULL,
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_segment` (`segment_id`, `is_current`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='转绘分镜生成版本';

CREATE TABLE `redraw_voice_library` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`   BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `name`       VARCHAR(64) NOT NULL,
  `voice_id`   VARCHAR(64) NULL,
  `sample_url` VARCHAR(1024) NULL,
  `remark`     VARCHAR(255) NULL,
  `source`     VARCHAR(16) NOT NULL DEFAULT 'library' COMMENT 'library/local',
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user` (`space_id`, `user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='音色库';

-- =====================================================================
-- 七、一键成片
-- =====================================================================

CREATE TABLE `drama_projects` (
  `id`                     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `space_id`               BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`                BIGINT UNSIGNED NOT NULL,
  `name`                   VARCHAR(64) NOT NULL,
  `style`                  VARCHAR(16) NOT NULL DEFAULT 'realistic' COMMENT 'realistic/3d/2.5d/2d',
  `aspect_ratio`           VARCHAR(16) NOT NULL DEFAULT '9:16' COMMENT '9:16 / 16:9',
  `duration_mode`          VARCHAR(24) NOT NULL DEFAULT 'auto' COMMENT 'per_1000_words/per_episode/auto/ai_decide',
  `duration_value`         INT NULL COMMENT '秒/集 或 秒/千字',
  `max_shot_seconds`       INT NOT NULL DEFAULT 30,
  `default_video_model_id` BIGINT UNSIGNED NULL,
  `default_resolution`     VARCHAR(16) NOT NULL DEFAULT '720P',
  `script_source`          VARCHAR(16) NOT NULL DEFAULT 'upload' COMMENT 'upload/range',
  `script_file_id`         BIGINT UNSIGNED NULL,
  `episode_range`          VARCHAR(32) NULL,
  `world_name`             VARCHAR(64) NULL,
  `world_desc`             TEXT NULL,
  `style_ref`              VARCHAR(300) NULL,
  `cover_url`              VARCHAR(1024) NULL,
  `status`                 VARCHAR(16) NOT NULL DEFAULT 'draft' COMMENT 'draft/producing/review/done',
  `is_deleted`             TINYINT NOT NULL DEFAULT 0,
  `created_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_time` (`space_id`, `user_id`, `is_deleted`, `updated_at`),
  KEY `idx_user_status` (`user_id`, `status`, `is_deleted`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='一键成片项目';

CREATE TABLE `drama_world_settings` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`  BIGINT UNSIGNED NOT NULL,
  `name`        VARCHAR(64) NOT NULL,
  `background`  TEXT NULL,
  `style_desc`  TEXT NULL,
  `is_default`  TINYINT NOT NULL DEFAULT 0,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project` (`project_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='世界设定';

CREATE TABLE `drama_episodes` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`        BIGINT UNSIGNED NOT NULL,
  `episode_no`        INT NOT NULL,
  `title`             VARCHAR(64) NULL,
  `script_text`       LONGTEXT NULL,
  `word_count`        INT NOT NULL DEFAULT 0,
  `review_status`     VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/approved',
  `parse_status`      VARCHAR(16) NOT NULL DEFAULT 'pending',
  `storyboard_status` VARCHAR(16) NOT NULL DEFAULT 'pending',
  `is_deleted`        TINYINT NOT NULL DEFAULT 0,
  `created_at`        DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`        DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_no` (`project_id`, `episode_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='一键成片分集';

CREATE TABLE `drama_assets` (
  `id`                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`           BIGINT UNSIGNED NOT NULL,
  `asset_type`           VARCHAR(16) NOT NULL COMMENT 'character/prop/scene',
  `name`                 VARCHAR(64) NOT NULL,
  `description`          TEXT NULL COMMENT '外观描述',
  `prompt`               TEXT NULL COMMENT '生成提示词',
  `background`           TEXT NULL COMMENT '身份/用途/氛围背景',
  `main_image_asset_id`  BIGINT UNSIGNED NULL,
  `episode_ids`          JSON NULL COMMENT '出场集 [1,2,5]',
  `review_status`        VARCHAR(16) NOT NULL DEFAULT 'extracting' COMMENT 'extracting/confirmed',
  `status`               VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/generating/ready/failed',
  `created_at`           DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`           DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_type` (`project_id`, `asset_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='一键成片资产（角色/道具/场景）';

CREATE TABLE `drama_asset_variants` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `asset_id`        BIGINT UNSIGNED NOT NULL,
  `name`            VARCHAR(64) NOT NULL,
  `description`     TEXT NULL COMMENT '外观差异描述',
  `image_asset_id`  BIGINT UNSIGNED NULL,
  `status`          VARCHAR(16) NOT NULL DEFAULT 'pending',
  `created_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_asset` (`asset_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='资产变体（多套造型）';

CREATE TABLE `drama_asset_supplements` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `asset_id`        BIGINT UNSIGNED NOT NULL,
  `kind`            VARCHAR(16) NOT NULL COMMENT 'supplement=补充图 / reverse_shot=反打图',
  `image_asset_id`  BIGINT UNSIGNED NULL,
  `prompt`          TEXT NULL,
  `created_at`      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_asset` (`asset_id`, `kind`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='资产补充图/反打图';

CREATE TABLE `drama_voices` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`  BIGINT UNSIGNED NOT NULL,
  `asset_id`    BIGINT UNSIGNED NULL COMMENT '关联角色',
  `voice_id`    VARCHAR(64) NOT NULL,
  `voice_name`  VARCHAR(64) NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project` (`project_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='角色音色设定';

CREATE TABLE `drama_scenes` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`     BIGINT UNSIGNED NOT NULL,
  `episode_id`     BIGINT UNSIGNED NOT NULL,
  `scene_no`       INT NOT NULL,
  `name`           VARCHAR(128) NULL,
  `script_text`    TEXT NULL,
  `confirm_status` VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/confirmed',
  `sort_order`     INT NOT NULL DEFAULT 0,
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_episode` (`episode_id`, `sort_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='分场';

CREATE TABLE `drama_shots` (
  `id`                     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`             BIGINT UNSIGNED NOT NULL,
  `episode_id`             BIGINT UNSIGNED NOT NULL,
  `scene_id`               BIGINT UNSIGNED NULL,
  `sort_order`             INT NOT NULL DEFAULT 0,
  `shot_no`                INT NOT NULL DEFAULT 1,
  `script_text`            TEXT NULL COMMENT '该镜剧本原文',
  `prompt`                 TEXT NULL COMMENT '生成提示词（画面/运镜/对白）',
  `video_model_id`         BIGINT UNSIGNED NULL,
  `resolution`             VARCHAR(16) NULL,
  `duration_sec`           INT NULL,
  `mode`                   VARCHAR(24) NULL COMMENT 'text/first_frame/first_last_frame/reference',
  `refs`                   JSON NULL COMMENT '关联资产 [{asset_id,type,role}]',
  `extra_refs`             JSON NULL COMMENT '额外参考图/音频',
  `station_image_asset_id` BIGINT UNSIGNED NULL COMMENT '开场站位图',
  `confirm_status`         VARCHAR(16) NOT NULL DEFAULT 'pending',
  `status`                 VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/generating/done/failed',
  `created_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`             DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_episode_sort` (`episode_id`, `sort_order`),
  KEY `idx_scene` (`scene_id`),
  KEY `idx_project_status` (`project_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='分镜（镜头）';

CREATE TABLE `drama_shot_versions` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `shot_id`          BIGINT UNSIGNED NOT NULL,
  `task_id`          BIGINT UNSIGNED NULL,
  `video_asset_id`   BIGINT UNSIGNED NULL,
  `params`           JSON NULL COMMENT '制作参数快照（可复用）',
  `tag`              VARCHAR(16) NOT NULL DEFAULT 'usable' COMMENT 'usable/discarded',
  `is_selected`      TINYINT NOT NULL DEFAULT 0,
  `source`           VARCHAR(16) NOT NULL DEFAULT 'generated' COMMENT 'generated/imported',
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_shot` (`shot_id`, `is_selected`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='镜头成片版本';

CREATE TABLE `drama_timelines` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`  BIGINT UNSIGNED NOT NULL,
  `episode_id`  BIGINT UNSIGNED NOT NULL,
  `items`       JSON NOT NULL COMMENT '[{shot_id,version_id,in_ms,out_ms}]',
  `bgm_asset_id` BIGINT UNSIGNED NULL,
  `bgm_config`  JSON NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'draft',
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_episode` (`episode_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='时间线';

CREATE TABLE `drama_exports` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`  BIGINT UNSIGNED NOT NULL,
  `episode_id`  BIGINT UNSIGNED NULL,
  `file_id`     BIGINT UNSIGNED NULL,
  `url`         VARCHAR(1024) NULL,
  `duration_ms` INT NULL,
  `size_bytes`  BIGINT NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/running/succeeded/failed',
  `task_id`     BIGINT UNSIGNED NULL,
  `expires_at`  DATETIME(3) NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project` (`project_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='导出成片';

CREATE TABLE `drama_pipeline_runs` (
  `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `project_id`     BIGINT UNSIGNED NOT NULL,
  `space_id`       BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `user_id`        BIGINT UNSIGNED NOT NULL,
  `mode`           VARCHAR(16) NOT NULL DEFAULT 'auto_gate' COMMENT 'auto / auto_gate',
  `status`         VARCHAR(24) NOT NULL DEFAULT 'running' COMMENT 'running/paused/awaiting_review/succeeded/failed/canceled',
  `current_step`   VARCHAR(32) NULL,
  `estimate_min`   BIGINT NOT NULL DEFAULT 0,
  `estimate_max`   BIGINT NOT NULL DEFAULT 0,
  `actual_points`  BIGINT NOT NULL DEFAULT 0,
  `started_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `finished_at`    DATETIME(3) NULL,
  `created_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_project_status` (`project_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='一键成片运行实例';

CREATE TABLE `drama_pipeline_steps` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `run_id`      BIGINT UNSIGNED NOT NULL,
  `project_id`  BIGINT UNSIGNED NOT NULL,
  `step_key`    VARCHAR(32) NOT NULL COMMENT 'script_parse/episode_split/asset_extract/asset_image/storyboard/shot_video/timeline/export',
  `step_name`   VARCHAR(64) NOT NULL,
  `episode_id`  BIGINT UNSIGNED NULL,
  `ref_id`      BIGINT UNSIGNED NULL COMMENT '关联资产/镜头ID',
  `depends_on`  JSON NULL COMMENT '依赖步骤ID数组',
  `status`      VARCHAR(24) NOT NULL DEFAULT 'pending' COMMENT 'pending/queued/running/awaiting_review/succeeded/failed/skipped/canceled',
  `task_id`     BIGINT UNSIGNED NULL,
  `attempt`     INT NOT NULL DEFAULT 0,
  `error_msg`   VARCHAR(512) NULL,
  `started_at`  DATETIME(3) NULL,
  `finished_at` DATETIME(3) NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_run_step_ref` (`run_id`, `step_key`, `episode_id`, `ref_id`),
  KEY `idx_run_status` (`run_id`, `status`),
  KEY `idx_project_step` (`project_id`, `step_key`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='一键成片流水线步骤';

-- =====================================================================
-- 八、运营后台与审计（D5）
-- =====================================================================

-- 独立管理员身份，不与普通用户共用 token 权限
CREATE TABLE `admin_users` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `username`      VARCHAR(64) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `display_name`  VARCHAR(64) NOT NULL DEFAULT '',
  `role`          VARCHAR(24) NOT NULL DEFAULT 'operator' COMMENT 'super_admin/operator/finance/support',
  `permissions`   JSON NULL COMMENT '细粒度权限，NULL=按角色默认',
  `status`        TINYINT NOT NULL DEFAULT 1,
  `last_login_at` DATETIME(3) NULL,
  `last_login_ip` VARCHAR(45) NULL,
  `created_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `updated_at`    DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运营后台账号';

CREATE TABLE `admin_sessions` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `admin_id`   BIGINT UNSIGNED NOT NULL,
  `token_hash` CHAR(64) NOT NULL,
  `ip`         VARCHAR(45) NULL,
  `expires_at` DATETIME(3) NOT NULL,
  `revoked_at` DATETIME(3) NULL,
  `created_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_token_hash` (`token_hash`),
  KEY `idx_admin` (`admin_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='后台会话';

CREATE TABLE `user_credit_limits` (
  `user_id`               BIGINT UNSIGNED NOT NULL,
  `max_concurrent_video`  INT NULL COMMENT 'NULL=用系统默认',
  `max_concurrent_image`  INT NULL,
  `daily_points_limit`    BIGINT NULL COMMENT '单日消耗上限',
  `monthly_points_limit`  BIGINT NULL,
  `note`                  VARCHAR(255) NULL,
  `updated_by`            BIGINT UNSIGNED NULL,
  `updated_at`            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户级限额（大客户/风控）';

CREATE TABLE `reconcile_snapshots` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `snapshot_date`    DATE NOT NULL,
  `user_id`          BIGINT UNSIGNED NULL COMMENT 'NULL=全量',
  `account_available` BIGINT NOT NULL DEFAULT 0 COMMENT 'credit_accounts.available_points',
  `grants_remaining` BIGINT NOT NULL DEFAULT 0 COMMENT 'SUM(credit_grants.remaining_points)',
  `diff_points`      BIGINT NOT NULL DEFAULT 0 COMMENT '两者差额，非 0 即异常',
  `ledger_net`       BIGINT NOT NULL DEFAULT 0 COMMENT 'SUM(credit_ledger.points)',
  `detail`           JSON NULL,
  `status`           VARCHAR(16) NOT NULL DEFAULT 'ok' COMMENT 'ok/diff',
  `created_at`       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_date_status` (`snapshot_date`, `status`),
  KEY `idx_user_date` (`user_id`, `snapshot_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分对账快照（每日跑）';

CREATE TABLE `content_reports` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`     BIGINT UNSIGNED NULL,
  `target_type` VARCHAR(24) NOT NULL COMMENT 'asset/task/project',
  `target_id`   BIGINT UNSIGNED NOT NULL,
  `reason`      VARCHAR(64) NOT NULL,
  `detail`      VARCHAR(1000) NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/handled/rejected',
  `handled_by`  BIGINT UNSIGNED NULL,
  `handled_at`  DATETIME(3) NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_status_time` (`status`, `created_at`),
  KEY `idx_target` (`target_type`, `target_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='内容举报（生成内容合规要求）';

CREATE TABLE `audit_logs` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `actor_type`  VARCHAR(16) NOT NULL DEFAULT 'user' COMMENT 'user / admin / system',
  `user_id`     BIGINT UNSIGNED NULL,
  `admin_id`    BIGINT UNSIGNED NULL,
  `action`      VARCHAR(64) NOT NULL,
  `target_type` VARCHAR(32) NULL,
  `target_id`   BIGINT UNSIGNED NULL,
  `ip`          VARCHAR(45) NULL,
  `ua`          VARCHAR(255) NULL,
  `detail`      JSON NULL,
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  KEY `idx_user_time` (`user_id`, `created_at`),
  KEY `idx_admin_time` (`admin_id`, `created_at`),
  KEY `idx_action_time` (`action`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='写操作审计（积分调整/改价/补单必须写）';

CREATE TABLE `system_configs` (
  `config_key`  VARCHAR(64) NOT NULL,
  `config_value` JSON NOT NULL,
  `description` VARCHAR(255) NULL,
  `updated_by`  BIGINT UNSIGNED NULL,
  `updated_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`config_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统配置';

CREATE TABLE `invites` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `inviter_id`  BIGINT UNSIGNED NOT NULL,
  `invitee_id`  BIGINT UNSIGNED NOT NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'bound',
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_invitee` (`invitee_id`),
  KEY `idx_inviter` (`inviter_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='邀请关系（一期只记录，不发佣）';

CREATE TABLE `invite_rewards` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `inviter_id`  BIGINT UNSIGNED NOT NULL,
  `invitee_id`  BIGINT UNSIGNED NOT NULL,
  `order_id`    BIGINT UNSIGNED NOT NULL,
  `reward_fen`  INT NOT NULL,
  `status`      VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/withdrawing/paid/rejected',
  `created_at`  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_order` (`order_id`),
  KEY `idx_inviter` (`inviter_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='邀请返佣（二期）';

SET FOREIGN_KEY_CHECKS = 1;

-- =====================================================================
--  常用查询索引补充说明
--  1. 所有列表查询走 (space_id, user_id, 时间) 复合索引
--  2. tasks / credit_ledger 增长快，建议按 created_at 月度分区或 90 天归档
--  3. credit_ledger 只 INSERT，不 UPDATE/DELETE，修正走反向流水
--  4. space_id 一期恒为 0，作为索引首列不影响选择性（等值条件）
-- =====================================================================
