<script setup lang="ts">
/**
 * 選裝置型號：站台用過的型號排前面，下面是型號庫（捲到底接著載下一頁）；也可以按「瀏覽」照廠牌找。
 * 只負責選，選了之後要做什麼由外面決定。
 */
import { computed, h, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon, NSelect, NTag, useMessage, type SelectOption, type SelectGroupOption } from "naive-ui";
import DeviceLibraryBrowser from "@/components/DeviceLibraryBrowser.vue";
import { CheckIcon, ListIcon, SearchIcon } from "@/icons";
import { browseLibrary, detectDeviceModel, getDeviceModel, listDeviceModels, type DetectFrom, type DetectResult, type DeviceModel, type LibraryEntry } from "@/api/deviceModels";
import { apiErrMsg } from "@/api/client";
import { powerOf } from "@/faceplate/slots";

export interface PickedModel {
  /** 站台已有的型號；還沒選用過的只有 slug */
  id: string | null; slug: string | null; manufacturer: string; model: string; part_number: string | null;
  u_height: number; weight_kg: number | null; planning_w: number | null; device_type: string | null;
  ports: number; power: number; outlets: number;
  /** 電源可抽換、規格只列插槽：`power` 是插槽數，實際裝幾顆由使用者決定 */
  powerSlots: boolean;
}
const props = defineProps<{
  /** 給了就多一個「自動偵測」：依這台設備的整合資料找型號 */
  detectFrom?: DetectFrom;
  modelId?: string | null; placeholder?: string; disabled?: boolean }>();
const emit = defineEmits<{ (e: "pick", v: PickedModel | null): void }>();
const { t } = useI18n();
const msg = useMessage();

const value = ref<string | null>(null);
const site = ref<PickedModel[]>([]);
const library = ref<PickedModel[]>([]);
const loading = ref(false);
const err = ref("");
const known = new Map<string, PickedModel>();

const keyOf = (m: PickedModel) => (m.id ? `m:${m.id}` : `l:${m.slug}`);
const fromSite = (m: DeviceModel): PickedModel => ({
  id: m.id, slug: m.library_slug, manufacturer: m.manufacturer, model: m.model, part_number: m.part_number, u_height: m.u_height,
  weight_kg: m.weight_kg, planning_w: m.planning_w, device_type: m.device_type,
  ports: m.components.ports.length, power: powerOf(m.components).length, outlets: m.components.outlets.length,
  powerSlots: !m.components.power.length && powerOf(m.components).length > 0 });
const fromLibrary = (e: LibraryEntry): PickedModel => ({
  id: null, slug: e.slug, manufacturer: e.manufacturer, model: e.model, part_number: e.part_number, u_height: e.u_height,
  weight_kg: e.weight_kg, planning_w: e.planning_w ?? null, device_type: null, ports: e.ports, power: e.power, outlets: e.outlets, powerSlots: !!e.power_from_slots });

let seq = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
async function search(q: string) {
  const mine = ++seq;
  loading.value = true;
  try {
    const [s, l] = await Promise.all([listDeviceModels(q, 1, 50), browseLibrary({ q, limit: 50 })]);
    if (mine !== seq) return;
    err.value = "";
    query = q; libPage = 1; libTotal = l.total;
    site.value = s.items.map(fromSite);
    const used = new Set(site.value.map((m) => m.slug).filter(Boolean));
    library.value = l.items.map(fromLibrary).filter((m) => !used.has(m.slug));
    for (const m of [...site.value, ...library.value]) known.set(keyOf(m), m);
  } catch (e) { if (mine === seq) err.value = apiErrMsg(e); }
  finally { if (mine === seq) loading.value = false; }
}
let query = "", libPage = 1, libTotal = 0;
async function onScroll(e: Event) {
  const el = e.currentTarget as HTMLElement;
  if (loading.value || el.scrollTop + el.clientHeight < el.scrollHeight - 60 || libPage * 50 >= libTotal) return;
  const mine = seq;
  loading.value = true;
  try {
    const r = await browseLibrary({ q: query, limit: 50, page: libPage + 1 });
    if (mine !== seq) return;
    libPage += 1;
    const have = new Set([...site.value, ...library.value].map((m) => m.slug));
    const more = r.items.map(fromLibrary).filter((m) => !have.has(m.slug));
    for (const m of more) known.set(keyOf(m), m);
    library.value = [...library.value, ...more];
  } catch (x) { err.value = apiErrMsg(x); }
  finally { if (mine === seq) loading.value = false; }
}
const browsing = ref(false);
const detecting = ref(false);
/** 各來源講的不一樣時列出來讓人選 */
const found = ref<DetectResult["items"]>([]);
const sourceName = (s: string) => t(`device_models.from_${s}`);
async function detect() {
  detecting.value = true;
  found.value = [];
  try {
    const r = await detectDeviceModel(props.detectFrom ?? {});
    if (r.items.length > 1) found.value = r.items;
    else if (r.items.length) await take(r.items[0]);
    else if (r.seen.length) msg.warning(t("device_models.detect_no_match", { s: r.seen.map((x) => `${sourceName(x.source)}：${x.text}`).join("；") }), { duration: 10000, closable: true });
    else msg.info(t("device_models.detect_no_data"), { duration: 8000, closable: true });
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { detecting.value = false; }
}
async function take(x: DetectResult["items"][number]) {
  found.value = [];
  await onBrowsed([x.entry]);
  msg.success(t("device_models.detect_done", { m: `${x.entry.manufacturer} ${x.entry.model}`, s: sourceName(x.source), x: x.text }));
}
async function onBrowsed([e]: LibraryEntry[]) {
  browsing.value = false;
  let m = fromLibrary(e);
  if (e.model_id) try { m = fromSite(await getDeviceModel(e.model_id)); } catch { /* 剛被刪掉：照型號庫的那筆選 */ }
  known.set(keyOf(m), m);
  onUpdate(keyOf(m));
}
function onSearch(q: string) {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => void search(q), 250);
}
const opt = (m: PickedModel): SelectOption => ({ label: `${m.manufacturer} ${m.model}`, value: keyOf(m) });
const options = computed<(SelectOption | SelectGroupOption)[]>(() => {
  const out: (SelectOption | SelectGroupOption)[] = [];
  // 已選的那一筆不在這次結果裡也要留著，不然選單會顯示一串代碼
  const cur = value.value ? known.get(value.value) : null;
  const s = cur && ![...site.value, ...library.value].some((m) => keyOf(m) === value.value) ? [cur, ...site.value] : site.value;
  if (s.length) out.push({ type: "group", key: "site", label: t("device_models.pick_site"), children: s.map(opt) });
  if (library.value.length) out.push({ type: "group", key: "lib", label: t("device_models.pick_library"), children: library.value.map(opt) });
  return out;
});
function renderLabel(o: SelectOption | SelectGroupOption) {
  const m = o.type === "group" ? null : known.get(String(o.value));
  if (!m) return String(o.label ?? "");
  return h("div", { class: "dmp-opt", title: [`${m.manufacturer} ${m.model}`, m.part_number].filter(Boolean).join("  ") }, [
    h("span", { class: "dmp-name" }, `${m.manufacturer} ${m.model}`),
    m.part_number && m.part_number !== m.model ? h("span", { class: "dmp-part" }, m.part_number) : null,
    h(NTag, { size: "tiny", bordered: false }, () => (m.u_height ? `${m.u_height}U` : "0U")),
  ]);
}
function onUpdate(v: string | null) {
  value.value = v;
  emit("pick", v ? known.get(v) ?? null : null);
}
watch(() => props.modelId, async (id) => {
  if (!id) { if (value.value?.startsWith("m:")) value.value = null; return; }
  const key = `m:${id}`;
  if (!known.has(key)) {
    try { known.set(key, fromSite(await getDeviceModel(id))); } catch { return; }
  }
  value.value = key;
}, { immediate: true });
</script>

<template>
  <div class="dmp">
    <n-select :value="value" :options="options" filterable remote clearable :clear-filter-after-select="false"
              :loading="loading" :disabled="disabled" :render-label="renderLabel" data-testid="device-model-picker"
              :placeholder="placeholder ?? t('device_models.pick_ph')"
              :consistent-menu-width="false" :menu-props="{ class: 'dmp-menu' }"
              @focus="() => { if (!site.length && !library.length) void search(''); }"
              @search="onSearch" @scroll="onScroll" @update:value="onUpdate">
      <template #empty>{{ err || t("device_models.pick_empty") }}</template>
    </n-select>
    <n-button v-if="detectFrom" :disabled="disabled || detecting" :loading="detecting" :title="t('device_models.detect_hint')" data-testid="device-model-detect" @click="detect">
      <template #icon><n-icon><SearchIcon /></n-icon></template>{{ t("device_models.detect") }}
    </n-button>
    <n-button :disabled="disabled" data-testid="device-model-browse" @click="browsing = true">
      <template #icon><n-icon><ListIcon /></n-icon></template>{{ t("device_models.browse") }}
    </n-button>
    <div v-if="found.length" class="dmp-found" data-testid="device-model-found">
      <span>{{ t("device_models.detect_many") }}</span>
      <n-button v-for="x in found" :key="x.entry.slug" size="small" :title="x.text" @click="take(x)">
        <template #icon><n-icon><CheckIcon /></n-icon></template>{{ x.entry.manufacturer }} {{ x.entry.model }}（{{ sourceName(x.source) }}）
      </n-button>
    </div>
    <DeviceLibraryBrowser v-model:show="browsing" @pick="onBrowsed" />
  </div>
</template>

<style scoped>
.dmp { display: flex; flex-wrap: wrap; gap: 8px; width: 100%; }
.dmp > :first-child { flex: 1 1 200px; min-width: 0; }
.dmp-found { flex: 1 0 100%; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; font-size: 13px; }
</style>
<!-- 選項畫在 body 底下的彈出層，吃不到 scoped 樣式 -->
<style>
/* 欄位旁邊還有兩顆按鈕，選單跟著欄位寬就只剩廠牌看得到：自己定寬 */
.dmp-menu { width: min(600px, 94vw); }
.dmp-opt { display: flex; align-items: center; gap: 8px; min-width: 0; }
.dmp-name { flex: 0 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dmp-part { flex: 0 100 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; font-size: 12px; opacity: .6; white-space: nowrap; }
</style>
