<script lang="ts">
	import { mode, setMode } from 'mode-watcher';

	import { Button } from '#lib/components/ui/button';
	import {
		DropdownMenu,
		DropdownMenuContent,
		DropdownMenuItem,
		DropdownMenuTrigger
	} from '#lib/components/ui/dropdown-menu';
	import { Moon, Sun, Monitor } from '@lucide/svelte';

	type ThemeMode = 'light' | 'dark' | 'system';

	const options: { value: ThemeMode; label: string; icon: typeof Sun }[] = [
		{ value: 'light', label: 'Light', icon: Sun },
		{ value: 'dark', label: 'Dark', icon: Moon },
		{ value: 'system', label: 'System', icon: Monitor }
	];

	const current = $derived(options.find((option) => option.value === mode.current) ?? options[2]);
</script>

<DropdownMenu>
	<DropdownMenuTrigger>
		{#snippet child({ props })}
			<Button variant="ghost" size="icon" aria-label="Theme" {...props}>
				<current.icon class="size-4" />
			</Button>
		{/snippet}
	</DropdownMenuTrigger>
	<DropdownMenuContent align="end">
		{#each options as option (option.value)}
			<DropdownMenuItem onclick={() => setMode(option.value)}>
				<option.icon class="size-4" />
				{option.label}
				{#if option.value === current.value}
					<span class="ml-auto text-xs text-muted-foreground">Active</span>
				{/if}
			</DropdownMenuItem>
		{/each}
	</DropdownMenuContent>
</DropdownMenu>
