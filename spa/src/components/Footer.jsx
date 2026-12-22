import { Box, Link, Typography } from '@mui/material';
import { HELP_URL, MANUAL_URL, REPO_URL } from '../config/testRecords.js';

export default function Footer() {
  return (
    <Box sx={{ mt: 3, pt: 2, borderTop: 1, borderColor: 'divider', textAlign: 'center', color: 'text.secondary' }}>
      <Typography variant="body2">
        {/* The version is the engine's own, read from SJPlot.py when the page is built: see vite.config.js. */}
        <Link href={REPO_URL} target="_blank" rel="noopener">SJPlot</Link> {__SJPLOT_VERSION__} by JP Jones, conceived by Scott Wurcer
      </Typography>
      <Typography variant="body2" sx={{ mt: 1 }}>
        Need help? Read the{' '}
        <Link href={MANUAL_URL} target="_blank" rel="noopener">manual</Link>
        {' '}or try the{' '}
        <Link href={HELP_URL} target="_blank" rel="noopener">official thread at AudioScienceReview</Link>
      </Typography>
    </Box>
  );
}
