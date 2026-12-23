/- 第 5、6 课。只需 Lean 4 的默认环境。
   课程中的 total 对应 batch，scan 对应 drive，scan-eq 对应 ledger。 -/

-- 第 5 课。ok 把下标与这一次传入的列表联系起来。
def atOrder (xs : List String) (i : Nat) (ok : i < xs.length) : String :=
  xs[i]

#eval atOrder ["tea", "coffee", "tea"] 2 (by decide)
#eval ["tea", "coffee", "tea"][3]?

-- 首尾不同，防止错误地取第一项也得到 tea。
example : atOrder ["tea", "coffee", "milk"] 2 (by decide) = "milk" := rfl
example : (["tea", "coffee", "milk"][3]?) = none := rfl

-- 第 6 课。batch 只加本批。drive 先把首项记入账，再处理剩余订单。
def batch : List Nat → Nat
  | [] => 0
  | a :: rest => a + batch rest

def drive (start : Nat) : List Nat → Nat
  | [] => start
  | a :: rest => drive (start + a) rest

-- 允许从任意已记杯数出发，这样归纳假设也适用于更新后的起点。
theorem ledger (xs : List Nat) (start : Nat) :
    drive start xs = start + batch xs := by
  induction xs generalizing start with
  | nil => rfl
  | cons a rest ih =>
    calc
      drive start (a :: rest) = drive (start + a) rest := rfl
      _ = (start + a) + batch rest := ih (start + a)
      _ = start + (a + batch rest) := Nat.add_assoc start a (batch rest)
      _ = start + batch (a :: rest) := rfl

#eval drive 7 [1, 0, 1]
#print axioms ledger

-- 业务边界例。自然数可以得到 256，至于如何导出成字节，要另定规则。
example : drive 7 [] = 7 := rfl
example : drive 254 [1, 0, 1] = 256 := rfl
