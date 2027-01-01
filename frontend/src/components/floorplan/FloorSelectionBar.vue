<script setup lang="ts">
/** 選到東西時平面圖上方的操作列。沒選到東西時同一個位置寫操作方式，圖才不會上下跳。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon, NInput, NInputNumber } from "naive-ui";
import {
  AlignBottomIcon, AlignCenterIcon, AlignLeftIcon, AlignMiddleIcon, AlignRightIcon, AlignTopIcon, CloneIcon, DeleteIcon, DistributeHIcon, DistributeVIcon,
  FloorDoorIcon, FloorDoorRightIcon, LineUpIcon, RotateIcon,
} from "@/icons";
import KeyHint from "@/components/KeyHint.vue";
import { mod360, type AlignMode, type FloorItem } from "@/utils/floorplan";

const props = defineProps<{ items: FloorItem[]; /** 畫布單位是公釐 */ real: boolean; title: string }>();
const emit = defineEmits<{
  (e: "rotate"): void; (e: "align", m: AlignMode): void; (e: "distribute", a: "h" | "v"): void; (e: "line-up"): void;
  (e: "remove"): void; (e: "duplicate"): void; (e: "patch", p: Partial<FloorItem>, commit: boolean): void; (e: "commit"): void;
}>();
const { t } = useI18n();
const one = computed(() => (props.items.length === 1 ? props.items[0] : null));
const object = computed(() => (one.value?.kind === "object" ? one.value : null));
const ALIGN: { mode: AlignMode; icon: unknown }[] = [
  { mode: "left", icon: AlignLeftIcon }, { mode: "center", icon: AlignCenterIcon }, { mode: "right", icon: AlignRightIcon },
  { mode: "top", icon: AlignTopIcon }, { mode: "middle", icon: AlignMiddleIcon }, { mode: "bottom", icon: AlignBottomIcon },
];
const SWING = [{ key: "left", flip: false, icon: FloorDoorIcon }, { key: "right", flip: true, icon: FloorDoorRightIcon }];
const cm = (v: number) => Math.round(v / 10);
</script>

<template>
  <div class="bar" data-testid="fp-selection-bar">
    <template v-if="items.length">
      <b class="what">{{ title }}</b>
      <n-button size="small" data-testid="fp-rotate" :title="`${t('floorplan.rotate')}${t('floorplan.paren', { text: 'R' })}`" @click="emit('rotate')">
        <template #icon><n-icon><RotateIcon /></n-icon></template>{{ t("floorplan.rotate") }}
      </n-button>
      <template v-if="one">
        <n-input-number size="small" :value="one.rot" :min="-360" :max="720" :step="15" :precision="0" style="width: 104px" :aria-label="t('floorplan.angle')"
                        data-testid="fp-angle" @update:value="(v) => v != null && emit('patch', { rot: mod360(v) }, true)"><template #suffix>°</template></n-input-number>
      </template>
      <span v-if="object?.type === 'door'" class="grp" role="group" :aria-label="t('floorplan.door_swing')">
        <n-button v-for="d in SWING" :key="d.key" size="small" quaternary :type="!!object.flip === d.flip ? 'primary' : 'default'" :aria-pressed="!!object.flip === d.flip"
                  :title="t('floorplan.door_swing_hint')" :data-testid="`fp-swing-${d.key}`" @click="emit('patch', { flip: d.flip }, true)">
          <template #icon><n-icon><component :is="d.icon" /></n-icon></template>{{ t(`floorplan.door_${d.key}`) }}
        </n-button>
      </span>
      <template v-if="object">
        <n-input size="small" :value="object.label ?? ''" :maxlength="64" :placeholder="t('floorplan.label')" style="width: 140px" data-testid="fp-label"
                 @update:value="(v) => emit('patch', { label: v || null }, false)" @blur="emit('commit')" @keydown.enter="($event.target as HTMLElement).blur()" />
        <template v-if="real">
          <n-input-number size="small" :value="cm(object.w)" :min="10" :max="20000" :show-button="false" style="width: 104px" :title="t('floorplan.w')"
                          @update:value="(v) => v && emit('patch', { w: v * 10 }, true)"><template #prefix>{{ t("floorplan.w") }}</template><template #suffix>cm</template></n-input-number>
          <n-input-number size="small" :value="cm(object.h)" :min="10" :max="20000" :show-button="false" style="width: 104px" :title="t('floorplan.d')"
                          @update:value="(v) => v && emit('patch', { h: v * 10 }, true)"><template #prefix>{{ t("floorplan.d") }}</template><template #suffix>cm</template></n-input-number>
        </template>
        <n-button size="small" :title="`${t('floorplan.duplicate')}${t('floorplan.paren', { text: 'Ctrl+D' })}`" @click="emit('duplicate')"><template #icon><n-icon><CloneIcon /></n-icon></template>{{ t("floorplan.duplicate") }}</n-button>
      </template>
      <template v-if="items.length > 1">
        <span class="grp" role="group" :aria-label="t('floorplan.align')">
          <n-button v-for="a in ALIGN" :key="a.mode" size="small" quaternary :title="t(`floorplan.align_${a.mode}`)" :aria-label="t(`floorplan.align_${a.mode}`)"
                    :data-testid="`fp-align-${a.mode}`" @click="emit('align', a.mode)"><template #icon><n-icon><component :is="a.icon" /></n-icon></template></n-button>
        </span>
        <span v-if="items.length > 2" class="grp" role="group" :aria-label="t('floorplan.distribute')">
          <n-button size="small" quaternary :title="t('floorplan.distribute_h')" :aria-label="t('floorplan.distribute_h')" data-testid="fp-dist-h" @click="emit('distribute', 'h')"><template #icon><n-icon><DistributeHIcon /></n-icon></template></n-button>
          <n-button size="small" quaternary :title="t('floorplan.distribute_v')" :aria-label="t('floorplan.distribute_v')" @click="emit('distribute', 'v')"><template #icon><n-icon><DistributeVIcon /></n-icon></template></n-button>
        </span>
        <n-button size="small" :title="t('floorplan.line_up_hint')" data-testid="fp-line-up" @click="emit('line-up')"><template #icon><n-icon><LineUpIcon /></n-icon></template>{{ t("floorplan.line_up") }}</n-button>
      </template>
      <n-button size="small" type="error" ghost :title="`${t('floorplan.take_off')}${t('floorplan.paren', { text: 'Delete' })}`" data-testid="fp-take-off" @click="emit('remove')">
        <template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("floorplan.take_off") }}
      </n-button>
    </template>
    <KeyHint v-else class="hint" :text="t('floorplan.edit_hint')" />
  </div>
</template>

<style scoped>
.bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 52px; box-sizing: border-box; margin-bottom: 8px; padding: 7px 10px;
  border: 1px solid rgba(127, 127, 127, 0.22); border-radius: 10px; background: rgba(127, 127, 127, 0.06);
}
.what { font-size: 13px; margin-right: 4px; max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.grp { display: inline-flex; border: 1px solid rgba(127, 127, 127, 0.3); border-radius: 4px; }
.hint { font-size: 12.5px; opacity: 0.75; line-height: 1.6; }
</style>
