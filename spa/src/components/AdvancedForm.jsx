import { Box, MenuItem, TextField, Typography } from '@mui/material';
import {
  PLOT_STYLES, RIAA_MODES, DEFAULT_PLOT_INFO, DEFAULT_EQUIP_INFO,
} from '../config/testRecords.js';
import { GRID } from './StandardForm.jsx';

const SHRINK = { inputLabel: { shrink: true } };

function Section({ title, children }) {
  return (
    <Box>
      <Typography variant="subtitle2" color="primary.light" sx={{ mb: 1.5 }}>{title}</Typography>
      <Box sx={GRID}>{children}</Box>
    </Box>
  );
}

/**
 * Advanced's fields. There is no Recording Type here: the RIAA settings are its own two boxes.
 * records: the test records, as the engine lists them.
 */
export default function AdvancedForm({ values, onChange, disabled, records }) {
  const set = (key, convert = (v) => v) => (e) => onChange({ ...values, [key]: convert(e.target.value) });
  const field = { size: 'small', fullWidth: true, disabled };

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <Section title="Metadata">
        <TextField {...field} label="Plot Info (Title)" placeholder={DEFAULT_PLOT_INFO} value={values.plotInfo}
          onChange={set('plotInfo')} autoComplete="off" slotProps={SHRINK} />
        <TextField {...field} label="Equipment Info" placeholder={DEFAULT_EQUIP_INFO} value={values.equipInfo}
          onChange={set('equipInfo')} slotProps={SHRINK} />
        <TextField {...field} label="Author" placeholder="Author Name" value={values.author}
          onChange={set('author')} autoComplete="off" slotProps={SHRINK} />
      </Section>

      <Section title="Sweep Extraction">
        <TextField {...field} select label="Test record (for sweep finding and record corrections)"
          value={values.testRecord} onChange={set('testRecord')}>
          {records.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
        </TextField>
        <TextField {...field} select label="Sweep Extraction" value={values.extractSweeps ? 1 : 0}
          onChange={set('extractSweeps', (v) => Number(v) === 1)}>
          <MenuItem value={0}>No Extraction</MenuItem>
          <MenuItem value={1}>Extract Sweeps</MenuItem>
        </TextField>
      </Section>

      <Section title="Plot Parameters">
        <TextField {...field} select label="Plot Style" value={values.plotStyle} onChange={set('plotStyle')}>
          {PLOT_STYLES.map((s) => <MenuItem key={s.value} value={s.value}>{s.label}</MenuItem>)}
        </TextField>
        <TextField {...field} type="number" label="Normalize (Hz)" value={values.normalize} onChange={set('normalize')} />
        <TextField {...field} type="number" label="Start Frequency (Hz)" placeholder="Optional: e.g., 20"
          value={values.startF} onChange={set('startF')} slotProps={SHRINK} />
        <TextField {...field} type="number" label="End Frequency (Hz)" placeholder="Optional: e.g., 20000"
          value={values.endF} onChange={set('endF')} slotProps={SHRINK} />
        <TextField {...field} select label="Normalization Mode" value={values.normMode} onChange={set('normMode')}>
          <MenuItem value="relative">Relative</MenuItem>
          <MenuItem value="absolute">Absolute</MenuItem>
        </TextField>
      </Section>

      <Section title="Audio Processing">
        <TextField {...field} select label="RIAA Mode" value={values.riaaMode} onChange={set('riaaMode', Number)}>
          {RIAA_MODES.map((m) => <MenuItem key={m.value} value={m.value}>{m.label}</MenuItem>)}
        </TextField>
        <TextField {...field} select label="RIAA Inverse" value={values.riaaInverse ? 'true' : 'false'}
          onChange={set('riaaInverse', (v) => v === 'true')}>
          <MenuItem value="true">Yes</MenuItem>
          <MenuItem value="false">No</MenuItem>
        </TextField>
      </Section>
    </Box>
  );
}
