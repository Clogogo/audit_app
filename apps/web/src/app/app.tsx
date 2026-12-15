import { BrowserRouter, Navigate, Routes, Route } from 'react-router-dom';
import { NotificationProvider } from '../hooks';
import { AuthProvider } from '../contexts/AuthContext';
import { ProtectedRoute } from '../components/ProtectedRoute';
import { PermissionRoute } from '../components/PermissionRoute';
import { HomeRoute } from '../components/HomeRoute';
import { Layout } from '../components/Layout';
import { Login } from '../pages/Login';
import { Register } from '../pages/Register';
import { ForgotPassword } from '../pages/ForgotPassword';
import { ResetPassword } from '../pages/ResetPassword';
import { Transactions } from '../pages/Transactions';
import { Upload } from '../pages/Upload';
import { Reconciliation } from '../pages/Reconciliation';
import { AuditLog } from '../pages/AuditLog';
import { Reports } from '../pages/Reports';
import { Banks } from '../pages/Banks';
import BankAccountReports from '../pages/BankAccountReports';
import { Tax } from '../pages/Tax';
import { FinancialStatements } from '../pages/FinancialStatements';
import { Assets } from '../pages/Assets';
import { TaxCalendar } from '../pages/TaxCalendar';
import { StaffLoans } from '../pages/StaffLoans';
import { AdvancePayments } from '../pages/AdvancePayments';
import { TeacherBonuses } from '../pages/TeacherBonuses';
import { StaffDirectory } from '../pages/StaffDirectory';
import { ClassDetail } from '../pages/ClassDetail';
import { Classes } from '../pages/Classes';
import { Families } from '../pages/Families';
import { FamilyDetail } from '../pages/FamilyDetail';
import { Payments } from '../pages/Payments';
import { Payroll } from '../pages/Payroll';
import { ChartOfAccounts } from '../pages/ChartOfAccounts';
import { AccountingReports } from '../pages/AccountingReports';
import { FinancialReports } from '../pages/FinancialReports';
import { FinancialReport } from '../pages/FinancialReport';
import { Terms } from '../pages/Terms';
import { SchoolLoans } from '../pages/SchoolLoans';
import { UserManagement } from '../pages/UserManagement';
import { RoleManagement } from '../pages/RoleManagement';
import { InventoryItems } from '../pages/InventoryItems';
import { StockRequests } from '../pages/StockRequests';
import { StockMovements } from '../pages/StockMovements';
import { InventoryReport } from '../pages/InventoryReport';
import { SchoolProfile } from '../pages/SchoolProfile';
import { SchoolCalendar } from '../pages/SchoolCalendar';
import { SystemLog } from '../pages/SystemLog';
import { Library } from '../pages/Library';

export function App() {
  return (
    <NotificationProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />

            {/* "/" shows the Landing page signed-out, or the Dashboard
                (any active logged-in user, regardless of role) signed-in. */}
            <Route path="/" element={<HomeRoute />} />

            {/* Protected routes */}
            <Route
              path="/*"
              element={
                <ProtectedRoute>
                  <Layout>
                    <Routes>
                      <Route path="/school-calendar" element={<SchoolCalendar />} />
                      <Route path="/transactions" element={<PermissionRoute permission="transactions"><Transactions /></PermissionRoute>} />
                      <Route path="/upload" element={<PermissionRoute permission="banking"><Upload /></PermissionRoute>} />
                      <Route path="/reconciliation" element={<PermissionRoute permission="banking"><Reconciliation /></PermissionRoute>} />
                      <Route path="/audit-log" element={<PermissionRoute permission="audit_log"><AuditLog /></PermissionRoute>} />
                      <Route path="/reports" element={<PermissionRoute permission="banking"><Reports /></PermissionRoute>} />
                      <Route path="/bank-reports" element={<PermissionRoute permission="banking"><BankAccountReports /></PermissionRoute>} />
                      <Route path="/banks" element={<PermissionRoute permission="banking"><Banks /></PermissionRoute>} />
                      <Route path="/financial-reports" element={<PermissionRoute permission="tax"><FinancialReports /></PermissionRoute>} />
                      <Route path="/financial-reports/:slug" element={<PermissionRoute permission="tax"><FinancialReport /></PermissionRoute>} />
                      <Route path="/tax" element={<PermissionRoute permission="tax"><Tax /></PermissionRoute>} />
                      <Route path="/tax/chart-of-accounts" element={<PermissionRoute permission="tax"><ChartOfAccounts /></PermissionRoute>} />
                      <Route path="/tax/accounting-reports" element={<PermissionRoute permission="tax"><AccountingReports /></PermissionRoute>} />
                      <Route path="/tax/financial-statements" element={<PermissionRoute permission="tax"><FinancialStatements /></PermissionRoute>} />
                      <Route path="/tax/assets" element={<PermissionRoute permission="tax"><Assets /></PermissionRoute>} />
                      <Route path="/tax/calendar" element={<PermissionRoute permission="tax"><TaxCalendar /></PermissionRoute>} />
                      <Route path="/tax/school-loans" element={<PermissionRoute permission="tax"><SchoolLoans /></PermissionRoute>} />
                      <Route path="/staff/directory" element={<PermissionRoute permission="staff"><StaffDirectory /></PermissionRoute>} />
                      <Route path="/students" element={<Navigate to="/enrollment/classes" replace />} />
                      <Route path="/enrollment/students" element={<Navigate to="/enrollment/classes" replace />} />
                      <Route path="/enrollment/classes" element={<PermissionRoute permission="transactions"><Classes /></PermissionRoute>} />
                      <Route path="/enrollment/families" element={<PermissionRoute permission="transactions"><Families /></PermissionRoute>} />
                      <Route path="/enrollment/families/:id" element={<PermissionRoute permission="transactions"><FamilyDetail /></PermissionRoute>} />
                      <Route path="/enrollment/classes/:code" element={<PermissionRoute permission="transactions"><ClassDetail /></PermissionRoute>} />
                      <Route path="/enrollment/payments" element={<PermissionRoute permission="transactions"><Payments /></PermissionRoute>} />
                      <Route path="/enrollment/payment-types" element={<Navigate to="/enrollment/payments" replace />} />
                      <Route path="/staff/loans" element={<PermissionRoute permission="staff"><StaffLoans /></PermissionRoute>} />
                      <Route path="/staff/advances" element={<PermissionRoute permission="staff"><AdvancePayments /></PermissionRoute>} />
                      <Route path="/staff/bonuses" element={<PermissionRoute permission="staff"><TeacherBonuses /></PermissionRoute>} />
                      <Route path="/staff/payroll" element={<PermissionRoute permission="staff"><Payroll /></PermissionRoute>} />
                      <Route path="/staff/payroll-reconciliation" element={<Navigate to="/staff/payroll" replace />} />
                      <Route path="/staff/terms" element={<PermissionRoute permission="staff"><Terms /></PermissionRoute>} />
                      <Route path="/inventory/items" element={<PermissionRoute permission="inventory"><InventoryItems /></PermissionRoute>} />
                      <Route path="/inventory/requests" element={<PermissionRoute permission="inventory"><StockRequests /></PermissionRoute>} />
                      <Route path="/inventory/movements" element={<PermissionRoute permission="inventory"><StockMovements /></PermissionRoute>} />
                      <Route path="/inventory/reports" element={<PermissionRoute permission="inventory"><InventoryReport /></PermissionRoute>} />
                      <Route path="/library" element={<PermissionRoute permission="inventory"><Library /></PermissionRoute>} />
                      <Route path="/system-log" element={<PermissionRoute permission="user_management"><SystemLog /></PermissionRoute>} />
                      <Route path="/school-profile" element={<PermissionRoute permission="user_management"><SchoolProfile /></PermissionRoute>} />
                      <Route path="/user-management" element={<PermissionRoute permission="user_management"><UserManagement /></PermissionRoute>} />
                      <Route path="/role-management" element={<PermissionRoute permission="user_management"><RoleManagement /></PermissionRoute>} />
                    </Routes>
                  </Layout>
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </NotificationProvider>
  );
}

export default App;
