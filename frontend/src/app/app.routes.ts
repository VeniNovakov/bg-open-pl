import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    title: 'Meets · BG Open Powerlifting',
    loadComponent: () => import('./pages/meets').then((m) => m.MeetsPage),
  },
  {
    path: 'meets/:slug',
    title: 'Meet · BG Open Powerlifting',
    loadComponent: () => import('./pages/meet').then((m) => m.MeetPage),
  },
  {
    path: 'rankings',
    title: 'Rankings · BG Open Powerlifting',
    loadComponent: () => import('./pages/rankings').then((m) => m.RankingsPage),
  },
  {
    path: 'records',
    title: 'Records · BG Open Powerlifting',
    loadComponent: () => import('./pages/records').then((m) => m.RecordsPage),
  },
  {
    path: 'clubs',
    title: 'Clubs · BG Open Powerlifting',
    loadComponent: () => import('./pages/clubs').then((m) => m.ClubsPage),
  },
  {
    // The name is a query parameter: club names can hold dots, which would 404 on reload.
    path: 'club',
    title: 'Club · BG Open Powerlifting',
    loadComponent: () => import('./pages/club').then((m) => m.ClubPage),
  },
  {
    path: 'my-clubs',
    title: 'My clubs · BG Open Powerlifting',
    loadComponent: () => import('./pages/my-clubs').then((m) => m.MyClubsPage),
  },
  {
    path: 'athletes/:sex/:name',
    title: 'Athlete · BG Open Powerlifting',
    loadComponent: () => import('./pages/athlete').then((m) => m.AthletePage),
  },
  {
    path: 'welcome',
    title: 'Create account · BG Open Powerlifting',
    loadComponent: () => import('./pages/welcome').then((m) => m.WelcomePage),
  },
  {
    path: 'admin',
    title: 'Admin · BG Open Powerlifting',
    loadComponent: () => import('./pages/admin').then((m) => m.AdminPage),
  },
  { path: '**', redirectTo: '' },
];
