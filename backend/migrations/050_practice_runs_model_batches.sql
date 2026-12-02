-- 练习轮次与助教隔几分钟一次的水写布观察。
-- 起笔（第一笔）也算见到笔迹；沾过邻条湿痕的练习整轮不入样。
CREATE TABLE practice_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    weave text NOT NULL CHECK (weave IN ('open','dense')),
    vent_open boolean NOT NULL,
    stroke_layers integer NOT NULL CHECK (stroke_layers BETWEEN 1 AND 4),
    origin text NOT NULL CHECK (origin IN ('original','makeup')),
    contaminated boolean NOT NULL DEFAULT false,
    recorded_by bigint NOT NULL REFERENCES users,
    recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE practice_observations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES practice_runs ON DELETE CASCADE,
    minute integer NOT NULL CHECK (minute BETWEEN 0 AND 45),
    visible boolean NOT NULL,
    adjacent_wet boolean NOT NULL DEFAULT false,
    observed_by bigint NOT NULL REFERENCES users,
    UNIQUE (run_id, minute)
);

-- 消退模型拟合批次。提交即登记，拟合由 worker 异步完成；
-- 同一时刻至多一个批次生效，晚算完的旧批次不能顶掉已生效的新批次。
CREATE TABLE model_batches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    note text,
    sealed_samples jsonb NOT NULL,
    sample_count integer NOT NULL CHECK (sample_count >= 0),
    excluded_contaminated integer NOT NULL DEFAULT 0,
    event_count integer NOT NULL DEFAULT 0,
    censored_count integer NOT NULL DEFAULT 0,
    status text NOT NULL DEFAULT 'fitting'
        CHECK (status IN ('fitting','active','failed')),
    error text,
    coefficients jsonb,
    digest text,
    activated_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
);
-- 任一时刻只允许一个生效批次（多个 fitting/failed 并存是允许的）。
CREATE UNIQUE INDEX one_active_model_batch ON model_batches((1)) WHERE status = 'active';

-- 预约钉在开单时生效的模型批次上，复查始终认这个批次。
ALTER TABLE zone_turns
    ADD COLUMN model_batch_id bigint REFERENCES model_batches(id);

-- 旧参考表已由 practice_runs/practice_observations 取代（原样本随种子回填）。
DROP TABLE fade_examples;
