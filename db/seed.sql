-- =====================================================================
--  初始数据 v2：商品套餐 / 供应商与通道 / 模型与多维计价 /
--              画布节点类型 / 协议文档 / 后台账号 / 系统配置
--  依赖 db/schema.sql
--
--  品牌与域名：沿用参考站（内部站点迁移，主体与备案不变）
--  定价：照搬参考站五档年付，另补月付档（价格可随时在后台改）
--
--  ★ 重要：cost_fen / cost_formula 为「供应商成本」示例值，
--    上线前必须用真实调用校准，否则毛利核算失真、视频类业务会亏钱。
-- =====================================================================

USE `aidrama`;
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. 商品：订阅套餐（1 元 = 20 积分）
--    年付五档照搬参考站：¥100 / ¥3000 / ¥3980 / ¥6980 / ¥9980
-- ---------------------------------------------------------------------

INSERT INTO `products`
(`product_code`,`type`,`tier_key`,`name`,`billing_cycle`,`price_fen`,`original_price_fen`,`credits`,`credits_per_month`,`features`,`is_highlight`,`sort_order`)
VALUES
('creator_standard_yearly','subscription','standard','体验版','yearly', 10000, 0, 2000, 2000, NULL, 0, 10),
('creator_starter_yearly', 'subscription','starter', '标准版','yearly',300000, 0, 60000,60000, NULL, 0, 20),
('creator_plus_yearly',    'subscription','plus',    '高阶版','yearly',398000, 0, 79600,79600, NULL, 0, 30),
('creator_premium_yearly', 'subscription','premium', '豪华版','yearly',698000, 0,139600,139600,NULL, 0, 40),
('creator_ultimate_yearly','subscription','ultimate','至尊版','yearly',998000, 0,199600,199600,NULL, 1, 50),

('creator_standard_monthly','subscription','standard','体验版','monthly', 20000, 0,  400,  400, NULL, 0, 11),
('creator_starter_monthly', 'subscription','starter', '标准版','monthly',100000, 0, 2000, 2000, NULL, 0, 21),
('creator_plus_monthly',    'subscription','plus',    '高阶版','monthly',200000, 0, 4000, 4000, NULL, 0, 31),
('creator_premium_monthly', 'subscription','premium', '豪华版','monthly',400000, 0, 8000, 8000, NULL, 0, 41),
('creator_ultimate_monthly','subscription','ultimate','至尊版','monthly',500000, 0,10000,10000, NULL, 1, 51);

UPDATE `products` SET `features` = JSON_ARRAY(
  JSON_OBJECT('label','通过资产素材实现原生真人形象视频生成','type','featured'),
  JSON_OBJECT('label','Seedance 2.5 音画同步，最长 30s','type','featured'),
  JSON_OBJECT('label','多视频模型：Seedance 2.0 / 2.5 系列、MiniMax H3、可灵 3.0、通义万相等','type','check'),
  JSON_OBJECT('label','更多低价视频模型可选','type','check'),
  JSON_OBJECT('label','多图像模型：GPT Image 2、Nano Banana（Banana 2 / Pro）、Seedream 5.0 等','type','check'),
  JSON_OBJECT('label','AI 剧本解析与智能分镜工作流','type','check'),
  JSON_OBJECT('label','完全无水印，商用无忧','type','check')
) WHERE `type` = 'subscription';

-- 积分单充包（1 元 = 20 积分）
INSERT INTO `products`
(`product_code`,`type`,`name`,`billing_cycle`,`price_fen`,`original_price_fen`,`credits`,`features`,`is_highlight`,`sort_order`)
VALUES
('pack_50',  'credit_pack','体验充值',NULL,  5000,  6000,  1000, NULL, 0, 10),
('pack_100', 'credit_pack','标准充值',NULL, 10000, 12000,  2000, NULL, 0, 20),
('pack_500', 'credit_pack','进阶充值',NULL, 50000, 60000, 10000, NULL, 1, 30),
('pack_1000','credit_pack','旗舰充值',NULL,100000,120000, 20000, NULL, 0, 40);

-- ---------------------------------------------------------------------
-- 2. 模型供应商（混合：官方直连为主，聚合平台兜底）
-- ---------------------------------------------------------------------

INSERT INTO `model_providers` (`provider_key`,`name`,`type`,`base_url`,`priority`,`status`) VALUES
('ark',        '火山方舟',     'official',   'https://ark.cn-beijing.volces.com/api/v3', 10, 1),
('openai',     'OpenAI',       'official',   'https://api.openai.com/v1',                20, 1),
('google',     'Google AI',    'official',   'https://generativelanguage.googleapis.com',30, 1),
('minimax',    'MiniMax',      'official',   'https://api.minimaxi.com/v1',              40, 1),
('kling',      '可灵',         'official',   'https://api.klingai.com',                  50, 1),
('dashscope',  '通义万相',     'official',   'https://dashscope.aliyuncs.com/api/v1',    60, 1),
('aggregator', '聚合中转平台', 'aggregator', 'https://your-aggregator.example.com/v1',   90, 1);

-- ---------------------------------------------------------------------
-- 3. 模型注册表
-- ---------------------------------------------------------------------

INSERT INTO `models`
(`model_key`,`provider_id`,`capability`,`display_name`,`description`,`capabilities`,`scenes`,`is_visible`,`sort_order`)
VALUES
-- 视频生成
('seedance-2.5', (SELECT id FROM model_providers WHERE provider_key='ark'),
 'text_to_video','Seedance 2.5','最长 30s 音画同步，多模态参考增强',
 JSON_OBJECT('durations',JSON_ARRAY(5,10,15,20,25,30),'resolutions',JSON_ARRAY('480P','720P','1080P'),
             'aspect_ratios',JSON_ARRAY('16:9','9:16','1:1','4:3','3:4'),
             'supports_audio',true,'supports_first_frame',true,'supports_first_last_frame',true,
             'supports_reference_video',true,'supports_video_edit',true,
             'max_reference_images',7,'prompt_max',2000,
             'requires_compliance_check',true),
 JSON_ARRAY('video_studio','canvas','drama','redraw'), 1, 10),

('seedance-2.0', (SELECT id FROM model_providers WHERE provider_key='ark'),
 'text_to_video','Seedance 2.0','720P 每秒不到 9 毛，15s 音画同步',
 JSON_OBJECT('durations',JSON_ARRAY(5,10,15),'resolutions',JSON_ARRAY('480P','720P'),
             'aspect_ratios',JSON_ARRAY('16:9','9:16','1:1'),
             'supports_audio',true,'supports_first_frame',true,'supports_reference_video',false,
             'supports_video_edit',false,
             'max_reference_images',4,'prompt_max',2000,'requires_compliance_check',true),
 JSON_ARRAY('video_studio','canvas','drama','redraw'), 1, 20),

('minimax-h3', (SELECT id FROM model_providers WHERE provider_key='minimax'),
 'text_to_video','MiniMax H3','通用文生视频',
 JSON_OBJECT('durations',JSON_ARRAY(6,10),'resolutions',JSON_ARRAY('720P','1080P'),
             'aspect_ratios',JSON_ARRAY('16:9','9:16','1:1'),'supports_audio',false,
             'supports_first_frame',true,'max_reference_images',1,'prompt_max',1500),
 JSON_ARRAY('video_studio','canvas','drama'), 1, 30),

('kling-3.0', (SELECT id FROM model_providers WHERE provider_key='kling'),
 'text_to_video','可灵 3.0','动作表现力强',
 JSON_OBJECT('durations',JSON_ARRAY(5,10),'resolutions',JSON_ARRAY('720P','1080P'),
             'aspect_ratios',JSON_ARRAY('16:9','9:16','1:1'),'supports_audio',false,
             'supports_first_frame',true,'supports_first_last_frame',true,
             'max_reference_images',2,'prompt_max',2500),
 JSON_ARRAY('video_studio','canvas','drama'), 1, 40),

('wanx-video', (SELECT id FROM model_providers WHERE provider_key='dashscope'),
 'text_to_video','通义万相','低价通用',
 JSON_OBJECT('durations',JSON_ARRAY(5),'resolutions',JSON_ARRAY('720P'),
             'aspect_ratios',JSON_ARRAY('16:9','9:16','1:1'),'supports_audio',false,
             'supports_first_frame',true,'max_reference_images',1,'prompt_max',800),
 JSON_ARRAY('video_studio','canvas'), 1, 50),

-- 图像生成
('gpt-image-2', (SELECT id FROM model_providers WHERE provider_key='openai'),
 'text_to_image','GPT Image 2','通用高质量生图与改图',
 JSON_OBJECT('size_options',JSON_ARRAY('1024x1024','1024x1536','1536x1024'),
             'quality_options',JSON_ARRAY('low','medium','high'),
             'max_images',4,'min_images',1,'max_reference_images',4,
             'extensions',JSON_ARRAY('png','jpeg','webp'),'prompt_max',32000),
 JSON_ARRAY('image_studio','canvas','drama','redraw'), 1, 10),

('nano-banana-2', (SELECT id FROM model_providers WHERE provider_key='google'),
 'text_to_image','Nano Banana 2','高性价比生图',
 JSON_OBJECT('size_options',JSON_ARRAY('1024x1024','1024x1536','1536x1024'),
             'quality_options',JSON_ARRAY('standard','hd'),
             'max_images',4,'min_images',1,'max_reference_images',6,
             'extensions',JSON_ARRAY('png','jpeg','webp'),'prompt_max',20000),
 JSON_ARRAY('image_studio','canvas','drama','redraw'), 1, 20),

('nano-banana-pro', (SELECT id FROM model_providers WHERE provider_key='google'),
 'text_to_image','Nano Banana Pro','复杂指令与文字渲染更强',
 JSON_OBJECT('size_options',JSON_ARRAY('1024x1024','1024x1536','1536x1024','2048x2048'),
             'quality_options',JSON_ARRAY('standard','hd'),
             'max_images',4,'min_images',1,'max_reference_images',6,
             'extensions',JSON_ARRAY('png','jpeg','webp'),'prompt_max',20000),
 JSON_ARRAY('image_studio','canvas','drama'), 1, 30),

('seedream-5.0', (SELECT id FROM model_providers WHERE provider_key='ark'),
 'text_to_image','Seedream 5.0','中文提示词友好',
 JSON_OBJECT('size_options',JSON_ARRAY('1024x1024','1024x1536','1536x1024'),
             'quality_options',JSON_ARRAY('standard','hd'),
             'max_images',4,'min_images',1,'max_reference_images',4,
             'extensions',JSON_ARRAY('png','jpeg','webp'),'prompt_max',20000),
 JSON_ARRAY('image_studio','canvas','drama','redraw'), 1, 40),

-- 视频理解（转绘分镜反推）
('ark-video-understanding', (SELECT id FROM model_providers WHERE provider_key='ark'),
 'video_understanding','视频理解模型','分镜切段与提示词反推',
 JSON_OBJECT('max_video_mb',2048,'supports_segment_infer',true,'default_fps',1),
 JSON_ARRAY('redraw'), 1, 10),

-- 文本推理
('doubao-pro', (SELECT id FROM model_providers WHERE provider_key='ark'),
 'llm','豆包 Pro','剧本解析与分镜设计',
 JSON_OBJECT('context_window',128000,'max_output',16384),
 JSON_ARRAY('drama','redraw','canvas'), 1, 10),

('deepseek-v3', (SELECT id FROM model_providers WHERE provider_key='aggregator'),
 'llm','DeepSeek V3','低成本推理（聚合通道）',
 JSON_OBJECT('context_window',64000,'max_output',8192),
 JSON_ARRAY('drama','redraw','canvas'), 1, 20),

-- 语音与音乐
('minimax-tts', (SELECT id FROM model_providers WHERE provider_key='minimax'),
 'tts','MiniMax 语音合成','角色配音',
 JSON_OBJECT('max_chars',5000,'supports_voice_clone',true),
 JSON_ARRAY('drama','canvas'), 1, 10),

('minimax-music', (SELECT id FROM model_providers WHERE provider_key='minimax'),
 'music','MiniMax 音乐生成','BGM',
 JSON_OBJECT('max_seconds',180),
 JSON_ARRAY('drama','canvas'), 1, 10),

-- 视频后处理
('video-enhance', (SELECT id FROM model_providers WHERE provider_key='aggregator'),
 'video_enhance','视频超清增强','极速预览/均衡增强/高保真/智能修复',
 JSON_OBJECT('tiers',JSON_ARRAY('fast','balanced','high_fidelity','repair'),
             'resolutions',JSON_ARRAY('standard','pro')),
 JSON_ARRAY('canvas','redraw'), 1, 10),

('subtitle-erase', (SELECT id FROM model_providers WHERE provider_key='aggregator'),
 'subtitle_erase','智能去字幕','自动识别或框选擦除',
 JSON_OBJECT('modes',JSON_ARRAY('auto','manual'),'tool_versions',JSON_ARRAY('v1','v2')),
 JSON_ARRAY('canvas','redraw'), 1, 10);

-- ---------------------------------------------------------------------
-- 4. 模型通道（混合来源：官方直连主通道 + 聚合平台备通道）
--    网关按 priority 选通道；主通道连续失败 3 次或 5 分钟错误率 >30% 自动切换
-- ---------------------------------------------------------------------

INSERT INTO `model_channels` (`model_id`,`provider_id`,`channel_type`,`provider_model_name`,`priority`,`weight`)
SELECT m.id, p.id, 'official', v.provider_model_name, 10, 100
FROM (
  SELECT 'seedance-2.5' AS mk, 'ark' AS provider_key, 'doubao-seedance-2-5' AS provider_model_name UNION ALL
  SELECT 'seedance-2.0','ark','doubao-seedance-2-0' UNION ALL
  SELECT 'minimax-h3','minimax','MiniMax-H3' UNION ALL
  SELECT 'kling-3.0','kling','kling-v3' UNION ALL
  SELECT 'wanx-video','dashscope','wan2.5-t2v-preview' UNION ALL
  SELECT 'gpt-image-2','openai','gpt-image-2' UNION ALL
  SELECT 'nano-banana-2','google','gemini-2.5-flash-image' UNION ALL
  SELECT 'nano-banana-pro','google','gemini-3-pro-image-preview' UNION ALL
  SELECT 'seedream-5.0','ark','doubao-seedream-5-0' UNION ALL
  SELECT 'ark-video-understanding','ark','doubao-vision-pro' UNION ALL
  SELECT 'doubao-pro','ark','doubao-1-5-pro-32k' UNION ALL
  SELECT 'deepseek-v3','aggregator','deepseek-chat' UNION ALL
  SELECT 'minimax-tts','minimax','speech-02-hd' UNION ALL
  SELECT 'minimax-music','minimax','music-2.0' UNION ALL
  SELECT 'video-enhance','aggregator','video-enhance' UNION ALL
  SELECT 'subtitle-erase','aggregator','subtitle-erase-v2'
) v
JOIN `models` m ON m.model_key = v.mk
JOIN `model_providers` p ON p.provider_key = v.provider_key;

-- 备通道（聚合平台兜底）：视频与图像主力模型各挂一条
INSERT INTO `model_channels` (`model_id`,`provider_id`,`channel_type`,`provider_model_name`,`priority`,`weight`)
SELECT m.id, (SELECT id FROM model_providers WHERE provider_key='aggregator'),
       'aggregator', CONCAT('agg/', m.model_key), 90, 100
FROM `models` m
WHERE m.model_key IN ('seedance-2.5','seedance-2.0','gpt-image-2','nano-banana-2','seedream-5.0');

-- ---------------------------------------------------------------------
-- 5. 计价规则（D2：人工定价 + 多维公式）
--
--  计算式：
--    points = round( max(min_points,
--                 unit_points * quantity
--                 * Π factors[dim][value]        -- 维度系数（缺省用 default_factor）
--                 + Σ addons[dim]                -- 加项（from 以上每单位 unit_points）
--              ) )，超过 max_points 则封顶
--
--  quantity 由 billing_mode 决定：
--    per_second  → duration          per_image → max_images
--    per_token   → max_tokens        per_char  → prompt_chars
--    per_minute  → video_duration_sec/60
--    per_task    → 1
--
--  ★ unit_points / cost_fen 均为示例值，上线前用真实成本校准
-- ---------------------------------------------------------------------

-- Seedance 2.5：最复杂的计价，11 个维度
INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`,`cost_formula`)
SELECT id,'per_second', 20, 100, 20000, 'ceil',
 JSON_OBJECT(
   'quantity','duration',
   'default_factor',1.0,
   'factors', JSON_OBJECT(
     'resolution',          JSON_OBJECT('480P',0.6,'720P',1.0,'1080P',1.8),
     'has_audio',           JSON_OBJECT('true',1.15,'false',1.0),
     'has_reference_video', JSON_OBJECT('true',1.25,'false',1.0),
     'is_video_edit',       JSON_OBJECT('true',1.30,'false',1.0),
     'aspect_ratio',        JSON_OBJECT('16:9',1.0,'9:16',1.0,'1:1',1.0,'4:3',1.05,'3:4',1.05)
   ),
   'addons', JSON_OBJECT(
     'reference_image_count',    JSON_OBJECT('from',1,'unit_points',2),
     'input_video_duration_sec', JSON_OBJECT('from',0,'unit_points',1)
   )
 ),
 45,
 JSON_OBJECT('quantity','duration','default_factor',1.0,
   'factors',JSON_OBJECT('resolution',JSON_OBJECT('480P',0.6,'720P',1.0,'1080P',1.8),
                         'has_audio',JSON_OBJECT('true',1.15,'false',1.0)))
FROM `models` WHERE model_key='seedance-2.5';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`,`cost_formula`)
SELECT id,'per_second', 18, 90, 12000, 'ceil',
 JSON_OBJECT('quantity','duration','default_factor',1.0,
   'factors',JSON_OBJECT('resolution',JSON_OBJECT('480P',0.6,'720P',1.0),
                         'has_audio',JSON_OBJECT('true',1.15,'false',1.0),
                         'aspect_ratio',JSON_OBJECT('16:9',1.0,'9:16',1.0,'1:1',1.0)),
   'addons',JSON_OBJECT('reference_image_count',JSON_OBJECT('from',1,'unit_points',2))),
 40, NULL
FROM `models` WHERE model_key='seedance-2.0';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_second', 15, 90, 8000, 'ceil',
 JSON_OBJECT('quantity','duration','default_factor',1.0,
   'factors',JSON_OBJECT('resolution',JSON_OBJECT('720P',1.0,'1080P',1.6),
                         'aspect_ratio',JSON_OBJECT('16:9',1.0,'9:16',1.0,'1:1',1.0))),
 35 FROM `models` WHERE model_key='minimax-h3';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_second', 18, 90, 8000, 'ceil',
 JSON_OBJECT('quantity','duration','default_factor',1.0,
   'factors',JSON_OBJECT('resolution',JSON_OBJECT('720P',1.0,'1080P',1.6),
                         'aspect_ratio',JSON_OBJECT('16:9',1.0,'9:16',1.0,'1:1',1.0))),
 42 FROM `models` WHERE model_key='kling-3.0';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_second', 8, 40, 3000, 'ceil',
 JSON_OBJECT('quantity','duration','default_factor',1.0,
   'factors',JSON_OBJECT('resolution',JSON_OBJECT('720P',1.0),
                         'aspect_ratio',JSON_OBJECT('16:9',1.0,'9:16',1.0,'1:1',1.0))),
 18 FROM `models` WHERE model_key='wanx-video';

-- 图像：quality / size / 参考图 都是维度
INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_image', 40, 40, 4000, 'ceil',
 JSON_OBJECT('quantity','max_images','default_factor',1.0,
   'factors',JSON_OBJECT('quality',JSON_OBJECT('low',0.6,'medium',1.0,'high',1.6),
                         'size',JSON_OBJECT('1024x1024',1.0,'1024x1536',1.15,'1536x1024',1.15)),
   'addons',JSON_OBJECT('reference_image_count',JSON_OBJECT('from',0,'unit_points',4))),
 90 FROM `models` WHERE model_key='gpt-image-2';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_image', 20, 20, 2000, 'ceil',
 JSON_OBJECT('quantity','max_images','default_factor',1.0,
   'factors',JSON_OBJECT('quality',JSON_OBJECT('standard',1.0,'hd',1.5),
                         'size',JSON_OBJECT('1024x1024',1.0,'1024x1536',1.15,'1536x1024',1.15)),
   'addons',JSON_OBJECT('reference_image_count',JSON_OBJECT('from',0,'unit_points',2))),
 45 FROM `models` WHERE model_key='nano-banana-2';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_image', 35, 35, 3000, 'ceil',
 JSON_OBJECT('quantity','max_images','default_factor',1.0,
   'factors',JSON_OBJECT('quality',JSON_OBJECT('standard',1.0,'hd',1.5),
                         'size',JSON_OBJECT('1024x1024',1.0,'1024x1536',1.15,'1536x1024',1.15,'2048x2048',1.8)),
   'addons',JSON_OBJECT('reference_image_count',JSON_OBJECT('from',0,'unit_points',3))),
 80 FROM `models` WHERE model_key='nano-banana-pro';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_image', 15, 15, 1500, 'ceil',
 JSON_OBJECT('quantity','max_images','default_factor',1.0,
   'factors',JSON_OBJECT('quality',JSON_OBJECT('standard',1.0,'hd',1.4),
                         'size',JSON_OBJECT('1024x1024',1.0,'1024x1536',1.15,'1536x1024',1.15)),
   'addons',JSON_OBJECT('reference_image_count',JSON_OBJECT('from',0,'unit_points',2))),
 32 FROM `models` WHERE model_key='seedream-5.0';

-- 视频理解：按抽帧量计费（duration × fps）
INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_minute', 60, 60, 5000, 'ceil',
 JSON_OBJECT('quantity','video_duration_sec','quantity_scale',0.0166667,'default_factor',1.0,
   'factors',JSON_OBJECT('video_fps',JSON_OBJECT('1',1.0,'2',1.8,'4',3.2)),
   'addons',JSON_OBJECT('prompt_chars',JSON_OBJECT('from',0,'unit_points',0))),
 130 FROM `models` WHERE model_key='ark-video-understanding';

-- LLM / TTS / 音乐
INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_token', 1, 10, 50000, 'ceil',
 JSON_OBJECT('quantity','max_tokens','quantity_scale',0.001,'default_factor',1.0,
   'addons',JSON_OBJECT('prompt_chars',JSON_OBJECT('from',0,'unit_points',0))),
 0 FROM `models` WHERE model_key='doubao-pro';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_token', 1, 5, 50000, 'ceil',
 JSON_OBJECT('quantity','max_tokens','quantity_scale',0.001,'default_factor',1.0),
 0 FROM `models` WHERE model_key='deepseek-v3';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_char', 1, 5, 5000, 'ceil',
 JSON_OBJECT('quantity','prompt_chars','default_factor',1.0,
   'addons',JSON_OBJECT('estimated_duration_sec',JSON_OBJECT('from',0,'unit_points',0))),
 0 FROM `models` WHERE model_key='minimax-tts';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_task', 30, 30, 300, 'ceil',
 JSON_OBJECT('quantity','__one__','default_factor',1.0),
 65 FROM `models` WHERE model_key='minimax-music';

-- 视频后处理
INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_second', 6, 30, 5000, 'ceil',
 JSON_OBJECT('quantity','duration_sec','default_factor',1.0,
   'factors',JSON_OBJECT('enhance_type',JSON_OBJECT('fast',0.6,'balanced',1.0,'high_fidelity',1.8,'repair',2.2),
                         'output_resolution',JSON_OBJECT('standard',1.0,'pro',1.5),
                         'output_fps',JSON_OBJECT('24',1.0,'30',1.15,'60',1.5))),
 14 FROM `models` WHERE model_key='video-enhance';

INSERT INTO `model_pricing`
(`model_id`,`billing_mode`,`unit_points`,`min_points`,`max_points`,`rounding`,`formula`,`cost_fen`)
SELECT id,'per_second', 4, 20, 5000, 'ceil',
 JSON_OBJECT('quantity','video_duration_sec','default_factor',1.0,
   'factors',JSON_OBJECT('tool_version',JSON_OBJECT('v1',1.0,'v2',1.3),
                         'time_segment_mode',JSON_OBJECT('full',1.0,'segmented',1.2))),
 9 FROM `models` WHERE model_key='subtitle-erase';

-- ---------------------------------------------------------------------
-- 6. 画布节点类型（后端下发，前端按 schema 渲染；加节点不改前端）
-- ---------------------------------------------------------------------

INSERT INTO `canvas_node_types`
(`type_key`,`category`,`display_name`,`icon`,`description`,`capability`,`input_schema`,`output_schema`,`handles`,`pricing_api`,`sort_order`)
VALUES
('text','input','文本','type','提示词、剧本、台词',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','text','type','textarea','label','文本内容','max',20000))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','text','type','string'))),
 JSON_ARRAY(JSON_OBJECT('id','out','direction','out','data_type','text','label','文本')),
 NULL, 10),

('image_upload','input','图片上传','image','上传参考图',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','file','type','file','accept',JSON_ARRAY('png','jpg','jpeg','webp'),'max_mb',30))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','url','type','string'))),
 JSON_ARRAY(JSON_OBJECT('id','out','direction','out','data_type','image','label','图片')),
 NULL, 20),

('video_upload','input','视频上传','video','上传参考视频',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','file','type','file','accept',JSON_ARRAY('mp4','mov'),'max_mb',2048))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','url','type','string'))),
 JSON_ARRAY(JSON_OBJECT('id','out','direction','out','data_type','video','label','视频')),
 NULL, 30),

('audio_upload','input','音频上传','mic','上传参考音频 / 音效',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','file','type','file','accept',JSON_ARRAY('mp3','wav','m4a','aac'),'max_mb',50))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','url','type','string'))),
 JSON_ARRAY(JSON_OBJECT('id','out','direction','out','data_type','audio','label','音频')),
 NULL, 35),

('image_gen','generate','图片生成','sparkles','文生图 / 图生图',
 'text_to_image',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','model_key','type','model','label','模型','required',true),
   JSON_OBJECT('key','prompt','type','textarea','label','提示词','required',true),
   JSON_OBJECT('key','size','type','select','label','尺寸'),
   JSON_OBJECT('key','quality','type','select','label','画质'),
   JSON_OBJECT('key','max_images','type','number','label','数量','min',1,'max',4))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','images','type','array'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in_text','direction','in','data_type','text','label','提示词'),
   JSON_OBJECT('id','in_ref','direction','in','data_type','image','label','参考图','multiple',true),
   JSON_OBJECT('id','out','direction','out','data_type','image','label','图片')),
 'credits/image-points', 40),

('video_gen','generate','视频生成','film','文生视频 / 图生视频 / 首尾帧',
 'text_to_video',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','model_key','type','model','label','模型','required',true),
   JSON_OBJECT('key','prompt','type','textarea','label','提示词','required',true),
   JSON_OBJECT('key','duration','type','select','label','时长'),
   JSON_OBJECT('key','resolution','type','select','label','分辨率'),
   JSON_OBJECT('key','aspect_ratio','type','select','label','比例'),
   JSON_OBJECT('key','has_audio','type','boolean','label','音画同步'))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','video','type','object'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in_text','direction','in','data_type','text','label','提示词'),
   JSON_OBJECT('id','in_first_frame','direction','in','data_type','image','label','首帧'),
   JSON_OBJECT('id','in_last_frame','direction','in','data_type','image','label','尾帧'),
   JSON_OBJECT('id','in_ref','direction','in','data_type','image','label','参考图','multiple',true),
   JSON_OBJECT('id','in_ref_video','direction','in','data_type','video','label','参考视频'),
   JSON_OBJECT('id','out','direction','out','data_type','video','label','视频')),
 'credits/video-points', 50),

('voice_gen','generate','语音合成','mic','角色配音',
 'tts',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','model_key','type','model','label','模型','required',true),
   JSON_OBJECT('key','text','type','textarea','label','台词','required',true),
   JSON_OBJECT('key','voice_id','type','voice','label','音色'))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','audio','type','object'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in_text','direction','in','data_type','text','label','台词'),
   JSON_OBJECT('id','out','direction','out','data_type','audio','label','音频')),
 'credits/voice-points', 60),

('music_gen','generate','音乐生成','music','BGM',
 'music',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','model_key','type','model','label','模型','required',true),
   JSON_OBJECT('key','prompt','type','textarea','label','风格描述','required',true))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','audio','type','object'))),
 JSON_ARRAY(JSON_OBJECT('id','out','direction','out','data_type','audio','label','音频')),
 'credits/voice-points', 70),

('llm','generate','AI 文本','brain','提示词扩写、剧本改写',
 'llm',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','model_key','type','model','label','模型','required',true),
   JSON_OBJECT('key','prompt','type','textarea','label','指令','required',true))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','text','type','string'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in_text','direction','in','data_type','text','label','输入'),
   JSON_OBJECT('id','out','direction','out','data_type','text','label','输出')),
 'credits/understanding-points', 80),

('image_process','process','图片处理','wand','裁剪/分割/标注/重绘/擦除/扩图/抠图/超清/全景',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','operation','type','select','label','操作','required',true,
     'options',JSON_ARRAY('crop','split','annotate','inpaint','erase','outpaint','matting','upscale','panorama')),
   JSON_OBJECT('key','params','type','object','label','参数'))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','images','type','array'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in','direction','in','data_type','image','label','图片'),
   JSON_OBJECT('id','out','direction','out','data_type','image','label','结果')),
 'credits/image-enhance-points', 90),

('video_enhance','process','视频增强','sparkles','超清增强',
 'video_enhance',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','enhance_type','type','select','label','档位','required',true),
   JSON_OBJECT('key','output_resolution','type','select','label','输出分辨率'),
   JSON_OBJECT('key','output_fps','type','select','label','输出帧率'))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','video','type','object'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in','direction','in','data_type','video','label','视频'),
   JSON_OBJECT('id','out','direction','out','data_type','video','label','结果')),
 'credits/video-enhance-points', 100),

('subtitle_erase','process','去字幕','eraser','自动识别或框选擦除',
 'subtitle_erase',
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','tool_version','type','select','label','工具版本'),
   JSON_OBJECT('key','time_segment_mode','type','select','label','范围'),
   JSON_OBJECT('key','time_segment_starts','type','array','label','起始时间'),
   JSON_OBJECT('key','time_segment_ends','type','array','label','结束时间'))),
 JSON_OBJECT('fields',JSON_ARRAY(JSON_OBJECT('key','video','type','object'))),
 JSON_ARRAY(
   JSON_OBJECT('id','in','direction','in','data_type','video','label','视频'),
   JSON_OBJECT('id','out','direction','out','data_type','video','label','结果')),
 'credits/video-subtitle-erase-points', 110),

('output','output','输出','download','汇总节点结果并保存到资产库',
 NULL,
 JSON_OBJECT('fields',JSON_ARRAY(
   JSON_OBJECT('key','name','type','text','label','名称'))),
 JSON_OBJECT('fields',JSON_ARRAY()),
 JSON_ARRAY(JSON_OBJECT('id','in','direction','in','data_type','any','label','输入','multiple',true)),
 NULL, 120);

-- ---------------------------------------------------------------------
-- 7. 协议文档（合规刚需：登录页要展示并让用户勾选）
-- ---------------------------------------------------------------------

INSERT INTO `site_documents` (`doc_type`,`version`,`title`,`content_url`,`is_current`) VALUES
('user_agreement',   'v1.0', '用户服务协议',   '/legal/user-agreement.html',   1),
('privacy_policy',   'v1.0', '隐私政策',       '/legal/privacy-policy.html',   1),
('member_agreement', 'v1.0', '会员服务协议',   '/legal/member-agreement.html', 1);

-- ---------------------------------------------------------------------
-- 8. 运营后台初始账号（密码请立即修改；bcrypt 示例值不可用）
-- ---------------------------------------------------------------------

-- 默认密码：ChangeMe@2026（bcrypt cost=10），上线前必须改
INSERT INTO `admin_users` (`username`,`password_hash`,`display_name`,`role`,`status`) VALUES
('admin', '$2b$10$CHANGE_ME_REPLACE_WITH_REAL_BCRYPT_HASH_ON_DEPLOY', '超级管理员', 'super_admin', 1);

-- ---------------------------------------------------------------------
-- 9. 系统配置
-- ---------------------------------------------------------------------

INSERT INTO `system_configs` (`config_key`,`config_value`,`description`) VALUES
('register_gift_points',    '0',    '注册赠送积分（二期再开，一期 0）'),
('invite_reward_rate',      '0.10', '邀请返佣比例（二期）'),
('points_per_fen',          '0.2',  '1 分 = 0.2 积分，即 1 元 = 20 积分'),
('order_expire_minutes',    '15',   '订单未支付超时时间'),
('wechat_qrcode_expire_min','120',  '微信 Native 二维码有效期（微信侧固定 2h）'),
('user_max_concurrent_video','3',   '单用户视频任务并发上限'),
('user_max_concurrent_image','5',   '单用户图片任务并发上限'),
('video_task_timeout_min',  '30',   '视频任务超时时间'),
('image_task_timeout_min',  '10',   '图片任务超时时间'),
('subscribe_points_valid_days','31','订阅积分有效期（天）'),
('purchase_points_valid_days','365','充值积分有效期（天）'),
('upload_max_video_mb',     '2048', '转绘原片单文件大小上限'),
('upload_max_image_mb',     '30',   '单张图片大小上限'),
('script_max_file_mb',      '10',   '剧本文件大小上限'),
('channel_failover_threshold','3',  '主通道连续失败次数达到该值触发切换'),
('channel_error_rate_threshold','0.30','5 分钟错误率超过该值触发切换'),
('maintenance_mode',        'false','维护模式开关');
