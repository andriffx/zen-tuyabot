<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import { Button } from '#lib/components/ui/button';
	import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { format } from '#lib/format';
	import { devices, type DeviceView } from '#lib/devices';
	import { Power, PowerOff, Settings } from '@lucide/svelte';

	let {
		device,
		canControl = false,
		busy = false,
		compact = false,
		onToggle,
		onEdit
	}: {
		device: DeviceView;
		canControl?: boolean;
		busy?: boolean;
		compact?: boolean;
		onToggle: (device: DeviceView, on: boolean) => void;
		onEdit?: (device: DeviceView) => void;
	} = $props();

	const online = $derived(devices.onlineOf(device));
	const switchOn = $derived(devices.switchOf(device));
	const hasPower = $derived('power' in (device.dps ?? {}));
	const typeLabel = $derived(
		device.type === 'bulb' ? 'Bulb' : device.type === 'plug' ? 'Smart plug' : device.type
	);
</script>

<Card class={compact ? 'gap-3 py-3' : ''}>
	<CardHeader class="flex flex-row items-start justify-between gap-2">
		<div class="min-w-0">
			<CardTitle class="flex items-center gap-2 truncate text-base">
				<span
					class="inline-block size-2 shrink-0 rounded-full {online ? 'bg-emerald-500' : 'bg-muted-foreground/40'}"
					aria-hidden="true"
				></span>
				{device.label}
			</CardTitle>
			<p class="mt-1 truncate text-xs text-muted-foreground">
				{device.name} · {typeLabel}
				{#if device.ip}· {device.ip}{/if}
			</p>
		</div>
		<div class="flex shrink-0 items-center gap-1">
			{#if switchOn !== null}
				<Badge variant={switchOn ? 'success' : 'secondary'}>{switchOn ? 'ON' : 'OFF'}</Badge>
			{:else}
				<Badge variant="outline">Unknown</Badge>
			{/if}
			{#if onEdit}
				<Button
					variant="ghost"
					size="icon"
					aria-label={`Edit settings for ${device.label}`}
					onclick={() => onEdit?.(device)}
				>
					<Settings aria-hidden="true" />
				</Button>
			{/if}
		</div>
	</CardHeader>

	{#if hasPower}
		<CardContent>
			<div class="grid grid-cols-3 gap-2 text-sm">
				<div>
					<div class="text-xs text-muted-foreground">Power</div>
					<div class="font-mono">{format.watts(device.live?.power_w)}</div>
				</div>
				<div>
					<div class="text-xs text-muted-foreground">Voltage</div>
					<div class="font-mono">{format.volts(device.live?.voltage_v)}</div>
				</div>
				<div>
					<div class="text-xs text-muted-foreground">Current</div>
					<div class="font-mono">{format.amps(device.live?.current_a)}</div>
				</div>
			</div>
		</CardContent>
	{/if}

	<CardFooter class="mt-auto flex-col items-start gap-3">
		<p class="text-xs text-muted-foreground">
			{online
				? `Updated ${format.age(device.live?.age_seconds)}`
				: devices.statusText({ success: online, online })}
		</p>

		{#if !compact}
			<div class="flex flex-wrap gap-2">
				<Button
					size="sm"
					variant={switchOn ? 'outline' : 'default'}
					disabled={!canControl || busy || !online}
					onclick={() => onToggle(device, true)}
				>
					<Power class="size-4" />
					Turn on
				</Button>
				<Button
					size="sm"
					variant="destructive"
					disabled={!canControl || busy || !online}
					onclick={() => onToggle(device, false)}
				>
					<PowerOff class="size-4" />
					Turn off
				</Button>
				<Button size="sm" variant="ghost" href="/devices/{device.id}">Details</Button>
			</div>
		{/if}
	</CardFooter>
</Card>
