/**
 * PM-OS 3.0 单向持久化 Store 工厂（Seed -> localStorage -> UI，支持 F5 刷新不丢与一键重置）
 */
export function createPersistedStore<T>(storageKey: string, seedData: T) {
  function load(): T {
    try {
      const raw = window.localStorage.getItem(storageKey);
      if (raw !== null) {
        return JSON.parse(raw) as T;
      }
    } catch {
      // 忽略存储读取异常并回退种子数据
    }
    save(seedData);
    return structuredClone(seedData);
  }

  function save(next: T): void {
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // 忽略私有模式或配额异常
    }
  }

  function reset(): T {
    const fresh = structuredClone(seedData);
    save(fresh);
    return fresh;
  }

  return { load, save, reset };
}
