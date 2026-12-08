<script lang="ts">
	import { Button } from '#lib/components/ui/button';
	import {
		Dialog,
		DialogContent,
		DialogDescription,
		DialogFooter,
		DialogHeader,
		DialogTitle
	} from '#lib/components/ui/dialog';

	let {
		open = $bindable(false),
		deviceLabel = '',
		onConfirm
	}: {
		open?: boolean;
		deviceLabel?: string;
		onConfirm: () => void;
	} = $props();
</script>

<Dialog bind:open>
	<DialogContent class="sm:max-w-sm">
		<DialogHeader>
			<DialogTitle>Confirm device control</DialogTitle>
			<DialogDescription>
				The watchdog can turn {deviceLabel} off automatically.
				Continue?
			</DialogDescription>
		</DialogHeader>
		<DialogFooter>
			<Button variant="outline" onclick={() => (open = false)}>Cancel</Button>
			<Button onclick={() => { open = false; onConfirm(); }}>Continue</Button>
		</DialogFooter>
	</DialogContent>
</Dialog>
