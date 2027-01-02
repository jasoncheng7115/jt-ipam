<script setup lang="ts">
/** 安裝或更換擴充卡：選卡（常用、型號庫、快速自訂）→ 預覽埠名、影響與設備圖 → 套用。每次改變都先跑 dry_run。 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NEmpty, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal, NPagination, NRadioButton, NRadioGroup, NSelect, NSpace, NSpin, NTabPane, NTabs, NTag, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { installCard, isDriveBay, pickCards, replaceCard, type CardModel, type CardPlan, type CardSource, type CardType, type DeviceBay } from "@/api/deviceCards";
import type { DeviceModel } from "@/api/deviceModels";
import CardPlanEffects from "@/components/CardPlanEffects.vue";
import CardPortMap from "@/components/CardPortMap.vue";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import { crowded, type SlotCard } from "@/faceplate/draw";
import { CancelIcon, ExpansionCardIcon, ReplaceIcon, SearchIcon } from "@/icons";
import { looseMatch } from "@/utils/looseMatch";

const props = defineProps<{ show: boolean; deviceId: string; model?: DeviceModel | null; bay: DeviceBay | null; cards: (SlotCard & { id: string })[]; /** 這個槽畫在哪一面；沒畫到就不顯示預覽圖 */ side?: "front" | "rear" | null }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "done"): void }>();
const { t } = useI18n();
const msg = useMessage();
const LIMIT = 30;
const MEDIA = ["1000base-t", "2.5gbase-t", "10gbase-t", "1000base-x-sfp", "10gbase-x-sfpp", "25gbase-x-sfp28", "40gbase-x-qsfpp", "100gbase-x-qsfp28", "16gfc-sfpp", "32gfc-sfp28", "sff-8644"];
const MEDIA_NAME: Record<string, string> = { "1000base-t": "RJ45 1G", "2.5gbase-t": "RJ45 2.5G", "10gbase-t": "RJ45 10G", "1000base-x-sfp": "SFP 1G", "10gbase-x-sfpp": "SFP+ 10G", "25gbase-x-sfp28": "SFP28 25G",
  "40gbase-x-qsfpp": "QSFP+ 40G", "100gbase-x-qsfp28": "QSFP28 100G", "16gfc-sfpp": "FC 16G", "32gfc-sfp28": "FC 32G", "sff-8644": "SAS SFF-8644" };

const tab = ref<"common" | "library" | "custom">("common");
const used = ref<CardModel[]>([]), builtin = ref<CardModel[]>([]), library = ref<CardModel[]>([]), total = ref(0), page = ref(1), q = ref("");
/** 型號庫只看一類；選項是符合搜尋的卡有哪幾類 */
const type = ref<CardType | null>(null), types = ref<CardType[]>([]), typeOpts = computed(() => types.value.map((v) => ({ label: t(`cards.type_${v}`), value: v })));
/** PCIe 卡實際占幾槽：換過散熱器、或機器的一槽本來就有兩槽寬時改 */
const span = ref<number | null>(null);
const loading = ref(false), planning = ref(false), saving = ref(false);
const picked = ref<{ key: string; source: CardSource } | null>(null);
const plan = ref<CardPlan | null>(null), planError = ref("");
const serial = ref(""), notes = ref(""), deleteCables = ref(false);
const map = ref<Record<number, string | null>>({});
const custom = ref<{ ports: number | null; media: string; height: "fh" | "lp" | null }>({ ports: 2, media: "10gbase-x-sfpp", height: null });
/** 5.25 吋、3.5 吋外接槽：選的是磁碟抽取架 */
const drive = computed(() => isDriveBay(props.bay?.kind));
const SIZES = [{ label: '2.5"', value: "2.5" }, { label: '3.5"', value: "3.5" }, { label: "M.2", value: "M.2" }, { label: "E3.S", value: "E3.S" }];
const cage = ref<{ drives: number | null; size: string; span: number }>({ drives: 4, size: "2.5", span: 1 });
/** 外接槽的配件很多：在常用清單裡直接篩選 */
const find = ref("");
const common = computed(() => [{ k: "used", items: used.value }, { k: "builtin", items: builtin.value }].map((g) => ({ ...g, items: g.items.filter((c) => looseMatch(find.value, `${nameOf(c)} ${c.description ?? ""}`)) })));
const replacing = computed(() => props.bay?.card ?? null);
const mediaOpts = MEDIA.map((v) => ({ label: MEDIA_NAME[v], value: v }));
const keyOf = (c: CardModel) => c.id ?? c.builtin ?? c.library ?? "";
const nameOf = (c: CardModel) => `${c.manufacturer} ${c.model}`.trim();

let seq = 0, planSeq = 0, timer: ReturnType<typeof setTimeout> | null = null;
async function load(to = 1) {
  if (!props.bay) return;
  const mine = ++seq;
  loading.value = true; page.value = to;
  try {
    const r = await pickCards(props.bay.kind, q.value, to, LIMIT, type.value);
    if (mine === seq) { used.value = r.used.filter((c) => c.used); builtin.value = r.builtin; library.value = r.library.items; total.value = r.library.total; types.value = type.value && !r.library.types.includes(type.value) ? [type.value, ...r.library.types] : r.library.types; }
  } catch (e) { if (mine === seq) msg.error(apiErrMsg(e)); }
  finally { if (mine === seq) loading.value = false; }
}
function onSearch() { if (timer) clearTimeout(timer); timer = setTimeout(() => void load(), 300); }
watch(() => props.show, (v) => {
  if (!v) return;
  tab.value = "common"; q.value = find.value = ""; type.value = null; picked.value = null; plan.value = null; planError.value = ""; map.value = {}; deleteCables.value = false;
  serial.value = ""; notes.value = ""; custom.value = { ports: 2, media: "10gbase-x-sfpp", height: null }; cage.value = { drives: props.bay?.kind === "fd" ? 2 : 4, size: "2.5", span: 1 };
  used.value = builtin.value = library.value = [];
  void load();
}, { immediate: true });

const body = (dry_run: boolean) => ({ card: span.value && !("custom" in picked.value!.source) ? { ...picked.value!.source, span: span.value } : picked.value!.source, serial: serial.value.trim() || null, notes: notes.value.trim() || null, dry_run });
/** 先問伺服器會發生什麼；`keepMap`：使用者改了對應，照他的 */
async function preview(keepMap = false) {
  if (!picked.value || !props.bay) return;
  const mine = ++planSeq;
  planning.value = true; planError.value = "";
  try {
    const r = replacing.value ? await replaceCard(props.deviceId, replacing.value.id, { ...body(true), delete_cables: deleteCables.value })
      : await installCard(props.deviceId, { ...body(true), bay_key: props.bay.key, ports: keepMap ? picks() : [] });
    if (mine !== planSeq) return;
    plan.value = r;
    if (!keepMap) map.value = Object.fromEntries(r.ports.map((p) => [p.no, p.port_id]));
  } catch (e) { if (mine === planSeq) { planError.value = apiErrMsg(e); if (!keepMap) plan.value = null; } }
  finally { if (mine === planSeq) planning.value = false; }
}
const picks = () => Object.entries(map.value).map(([no, port_id]) => ({ no: Number(no), port_id }));
function setSpan(n: number | null) { if (!n || n === (span.value ?? plan.value?.card.span)) return; span.value = n; void preview(true); }
function choose(key: string, source: CardSource) { picked.value = { key, source }; span.value = null; plan.value = null; void preview(); }
const pickCard = (c: CardModel) => choose(keyOf(c), c.id ? { card_model_id: c.id } : c.builtin ? { builtin: c.builtin } : { library: c.library! });
function pickCustom() {
  if (drive.value) { if (cage.value.drives) choose("custom", { custom: { drives: cage.value.drives, size: cage.value.size, span: cage.value.span } }); return; }
  const c = custom.value;
  if (!c.ports) return;
  choose("custom", { custom: { ports: c.ports, media: c.media, ...(c.height ? { height: c.height } : {}) } });
}
watch([custom, cage], () => { if (tab.value === "custom") pickCustom(); }, { deep: true });
watch(tab, (v) => { if (v === "custom") pickCustom(); });
watch(deleteCables, () => void preview(true));
function onMap(v: Record<number, string | null>) { map.value = v; void preview(true); }

/** 窄畫面的圖比框寬：捲到這個槽的位置 */
const plateBox = ref<HTMLElement | null>(null);
watch(() => plan.value?.card.model, async (v) => {
  if (!v) return;
  await nextTick();
  const box = plateBox.value, slot = box?.querySelector(".fp-active");
  if (box && slot) box.scrollLeft += slot.getBoundingClientRect().left - box.getBoundingClientRect().left - 24;
});
const shown = computed<SlotCard[]>(() => (plan.value && props.bay ? [...props.cards.filter((c) => c.bay_key !== props.bay!.key), { bay_key: props.bay.key, height: plan.value.card.height, ports: plan.value.card.ports, drives: plan.value.card.drives, span: plan.value.card.span, panel: plan.value.card.panel }] : props.cards));
const tight = computed(() => !!plan.value && !!props.bay && props.bay.kind === "pcie" && crowded({ bay_key: "", ports: plan.value.card.ports }, props.bay.height ?? plan.value.card.height));
/** 裝不進去的原因：全高的卡、或要占的槽不夠 */
const misfit = (c: CardModel) => (c.height === "fh" && props.bay?.height === "lp" ? t("cards.too_tall") : drive.value && c.span > (props.bay?.room ?? 1) ? t("cards.no_room", { n: c.span }) : "");
async function apply() {
  if (!props.bay || !picked.value) return;
  saving.value = true;
  try {
    if (replacing.value) await replaceCard(props.deviceId, replacing.value.id, { ...body(false), delete_cables: deleteCables.value });
    else await installCard(props.deviceId, { ...body(false), bay_key: props.bay.key, ports: picks() });
    msg.success(t(replacing.value ? "cards.replaced" : "cards.installed", { slot: props.bay.label }));
    emit("update:show", false); emit("done");
  } catch (e) { msg.error(apiErrMsg(e), { duration: 8000, closable: true }); }
  finally { saving.value = false; }
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 980px; max-width: 96vw" :mask-closable="!saving" :title="bay ? t(`cards.${replacing ? 'replace' : 'install'}_title${drive ? '_drives' : ''}`, { slot: bay.label }) : ''"
           data-testid="card-picker" @update:show="(v: boolean) => emit('update:show', v)">
    <div class="cp">
      <div class="cp-list">
        <n-tabs v-model:value="tab" type="segment" size="small">
          <n-tab-pane name="common" :tab="t('cards.tab_common')">
            <n-input v-if="drive" v-model:value="find" size="small" clearable :placeholder="t('cards.search_ph')" data-testid="card-find" style="margin-bottom: 8px"><template #prefix><n-icon><SearchIcon /></n-icon></template></n-input>
            <n-spin :show="loading">
              <div class="cp-scroll">
                <template v-for="g in common" :key="g.k">
                  <div v-if="g.items.length" class="cp-group">{{ t(`cards.group_${g.k}`) }}</div>
                  <button v-for="c in g.items" :key="keyOf(c)" type="button" class="cp-item" :class="{ on: picked?.key === keyOf(c) }" :disabled="!!misfit(c) || saving" :title="misfit(c)"
                          :data-testid="`card-pick-${keyOf(c)}`" @click="pickCard(c)">
                    <span>{{ nameOf(c) }}<small v-if="drive && c.description" class="cp-dim">{{ c.description }}</small></span>
                    <n-tag v-if="c.span > 1" size="tiny" :bordered="false">{{ t(drive ? "cards.span_n" : "cards.slots_n", { n: c.span }) }}</n-tag>
                    <n-tag v-if="c.height" size="tiny" :bordered="false">{{ t(`cards.h_${c.height}`) }}</n-tag>
                    <span v-if="c.used" class="cp-dim">{{ t(drive ? "cards.used_n_drives" : "cards.used_n", { n: c.used }) }}</span>
                  </button>
                </template>
                <n-empty v-if="!loading && !common.some((g) => g.items.length)" size="small" :description="t('cards.no_common')" />
              </div>
            </n-spin>
          </n-tab-pane>
          <n-tab-pane v-if="!drive" name="library" :tab="t('cards.tab_library')">
            <n-input v-model:value="q" size="small" clearable :placeholder="t('cards.library_ph')" data-testid="card-search" @update:value="onSearch"><template #prefix><n-icon><SearchIcon /></n-icon></template></n-input>
            <n-select v-if="bay?.kind === 'pcie'" v-model:value="type" size="small" clearable :options="typeOpts" :placeholder="t('cards.all_types')" data-testid="card-type" style="margin-top: 6px" @update:value="load()" />
            <n-spin :show="loading">
              <div class="cp-scroll" style="margin-top: 8px">
                <button v-for="c in library" :key="keyOf(c)" type="button" class="cp-item" :class="{ on: picked?.key === keyOf(c) }" :disabled="!!misfit(c) || saving" :title="misfit(c)" :data-testid="`card-pick-${keyOf(c)}`" @click="pickCard(c)">
                  <span>{{ nameOf(c) }}<small v-if="c.description" class="cp-dim">{{ c.description }}</small></span>
                  <template v-if="c.type === 'gpu'">
                    <n-tag size="tiny" :bordered="false">{{ t("cards.slots_n", { n: c.span }) }}</n-tag>
                    <n-tag v-if="c.height === 'lp'" size="tiny" :bordered="false">{{ t("cards.h_lp") }}</n-tag>
                  </template>
                  <span v-else class="cp-dim">{{ t("cards.ports_n", { n: c.ports.length }) }}</span>
                </button>
                <n-empty v-if="!loading && !library.length" size="small" :description="t('cards.no_library')" />
              </div>
            </n-spin>
            <n-pagination v-if="total > LIMIT" size="small" simple :page="page" :page-size="LIMIT" :item-count="total" style="margin-top: 8px" @update:page="load" />
          </n-tab-pane>
          <n-tab-pane name="custom" :tab="t('cards.tab_custom')">
            <n-form v-if="drive" label-placement="top" size="small">
              <n-form-item :label="t('cards.drive_count')"><n-input-number v-model:value="cage.drives" :min="1" :max="12" :precision="0" style="width: 100%" data-testid="cage-custom-drives" /></n-form-item>
              <n-form-item :label="t('cards.drive_size')"><n-select v-model:value="cage.size" :options="SIZES" data-testid="cage-custom-size" /></n-form-item>
              <n-form-item v-if="(bay?.room ?? 1) > 1" :label="t('cards.span')"><n-input-number v-model:value="cage.span" :min="1" :max="Math.min(3, bay?.room ?? 1)" :precision="0" style="width: 100%" data-testid="cage-custom-span" /></n-form-item>
            </n-form>
            <n-form v-else label-placement="top" size="small">
              <n-form-item :label="t('cards.port_count')"><n-input-number v-model:value="custom.ports" :min="1" :max="16" :precision="0" style="width: 100%" data-testid="card-custom-ports" /></n-form-item>
              <n-form-item :label="t('cards.port_kind')"><n-select v-model:value="custom.media" :options="mediaOpts" data-testid="card-custom-media" /></n-form-item>
              <n-form-item v-if="bay?.kind === 'pcie'" :label="t('cards.height')">
                <n-radio-group v-model:value="custom.height">
                  <n-radio-button :value="(null as any)">{{ t("cards.h_any") }}</n-radio-button>
                  <n-radio-button value="fh" :disabled="bay?.height === 'lp'">{{ t("cards.h_fh") }}</n-radio-button>
                  <n-radio-button value="lp">{{ t("cards.h_lp") }}</n-radio-button>
                </n-radio-group>
              </n-form-item>
            </n-form>
          </n-tab-pane>
        </n-tabs>
      </div>

      <div class="cp-side">
        <div v-if="!picked" class="cp-dim cp-hint">{{ t(drive ? "cards.pick_first_drives" : "cards.pick_first") }}</div>
        <template v-else>
          <n-alert v-if="planError" type="error" data-testid="card-plan-error">{{ planError }}</n-alert>
          <n-spin :show="planning && !plan">
            <div v-if="plan" class="cp-plan">
              <b data-testid="card-plan-name">{{ nameOf(plan.card) }}</b>
              <span v-if="drive && plan.card.description" class="cp-dim">{{ plan.card.description }}</span>
              <div v-if="side && model" ref="plateBox" class="cp-plate"><ModelFaceplate :model="model" :side="side" :cards="shown" :active="bay?.key" /></div>
              <n-alert v-if="tight" type="info">{{ t("cards.crowded") }}</n-alert>
              <template v-if="!replacing && plan.ports.length">
                <span class="cp-label">{{ t("cards.map_title") }}</span>
                <CardPortMap :rows="plan.ports.map((p) => ({ no: p.no, default_name: p.default_name ?? p.name, media: p.media, type: p.type }))" :value="map" :existing="plan.existing ?? []" :hints="plan.mac_hints" :disabled="saving" @update:value="onMap" />
              </template>
              <span v-if="!drive" class="cp-label">{{ t("cards.effects") }}</span>
              <CardPlanEffects v-if="!drive || plan.released.length" v-model:delete-cables="deleteCables" :plan="plan" :busy="planning || saving" />
              <div v-if="bay?.kind === 'pcie' && !(picked && 'custom' in picked.source)" class="cp-span">
                <span class="cp-label">{{ t("cards.slots_used") }}</span>
                <n-input-number :value="span ?? plan.card.span" size="small" :min="1" :max="4" :precision="0" :disabled="saving" style="width: 110px" data-testid="card-span" @update:value="setSpan" />
                <span class="cp-dim">{{ t("cards.slots_used_hint") }}</span>
              </div>
              <div class="cp-two">
                <n-form-item :label="t('cards.serial')" :show-feedback="false"><n-input v-model:value="serial" size="small" :maxlength="128" data-testid="card-serial" /></n-form-item>
                <n-form-item :label="t('common.description')" :show-feedback="false"><n-input v-model:value="notes" size="small" :maxlength="2000" /></n-form-item>
              </div>
            </div>
          </n-spin>
        </template>
      </div>
    </div>
    <template #footer>
      <n-space justify="end">
        <n-button :disabled="saving" @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="saving" :disabled="!plan || !!planError || planning || saving" data-testid="card-apply" @click="apply">
          <template #icon><n-icon><component :is="replacing ? ReplaceIcon : ExpansionCardIcon" /></n-icon></template>{{ t(replacing ? "cards.replace" : "cards.install") }}
        </n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.cp { display: grid; grid-template-columns: minmax(0, 340px) minmax(0, 1fr); gap: 18px; }
.cp-side { border-left: 1px solid var(--n-border-color, rgba(127, 127, 127, .25)); padding-left: 18px; min-width: 0; }
.cp-scroll { max-height: 52vh; overflow-y: auto; min-height: 120px; }
.cp-group { font-size: 12px; opacity: 0.65; margin: 8px 0 4px; }
.cp-item { display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 10px; border: 1px solid transparent; border-radius: 6px; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.cp-item > span:first-child { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.cp-item small { display: block; font-size: 12px; }
.cp-item:hover:not(:disabled) { background: rgba(127, 127, 127, 0.1); }
.cp-item.on { border-color: var(--primary-color, #18a058); background: rgba(24, 160, 88, 0.1); }
.cp-item:disabled { opacity: 0.45; cursor: not-allowed; }
.cp-dim { opacity: 0.65; font-size: 12px; flex: none; }
.cp-hint { padding: 40px 0; text-align: center; font-size: 13px; }
.cp-plan { display: grid; gap: 10px; }
.cp-plate { overflow-x: auto; }
.cp-plate :deep(.faceplate) { min-width: 480px; }
.cp-label { font-size: 12px; opacity: 0.7; }
.cp-span { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.cp-span .cp-dim { flex: 1 1 200px; }
.cp-two { display: flex; flex-wrap: wrap; gap: 0 12px; }
.cp-two > * { flex: 1 1 180px; min-width: 0; }
@media (max-width: 800px) {
  .cp { grid-template-columns: minmax(0, 1fr); }
  .cp-side { border-left: 0; padding-left: 0; border-top: 1px solid var(--n-border-color, rgba(127, 127, 127, .25)); padding-top: 14px; }
  .cp-scroll { max-height: 34vh; }
}
</style>
