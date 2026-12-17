[%' vim: sw=3:syntax=gosam
   Template file for <process_dir>/groups.f90

   This template should be processed by
   gosam.templates.Kinematics.KinematicsTemplate
'%]module     [% process_name asprefix=\_ %]groups[%
@if extension samurai %]
   use precision, only: ki_sam => ki
   use madds[%
@end @if %]
   use [% process_name asprefix=\_%]config, only: ki
   implicit none
   save

   private[%
   
@if use_flags_0 %]

   ! Flags for selecting diagrams at LO
   type lo_flags[%
   @for elements lo_flags delimiter=\  %]
      logical, public :: eval[% $_ assuffix=\_ %] = .true.[%
   @end @for %]
   end type
   
   public :: lo_flags
   
   logical, public, dimension([%
      min_diagram_0 %]:[% max_diagram_0 %]) :: evaluate_lo_diagram = .true.[%
@end @if %][%
@if use_flags_1 %]

   ! Flags for selecting diagrams at NLO
   type virt_flags[%
   @for elements nlo_flags delimiter=\  %]
      logical, public :: eval[% $_ assuffix=\_ %] = .true.[%
   @end @for %]
   end type

   public :: virt_flags
  
   logical, public, dimension(0:[% 
         count groups %]-1) :: evaluate_virt_group = .true.
   logical, public, dimension([%
      min_diagram_1%]:[% max_diagram_1 %]) :: evaluate_virt_diagram = .true.[%
@end @if %][%

@if use_flags_0 %][%
   @if use_flags_1 %]

   interface update_flags
      module procedure update_lo_flags
      module procedure update_virt_flags
   end interface

   public :: update_flags
   private :: update_lo_flags, update_virt_flags[%
   @else %]

   interface update_flags
      module procedure update_lo_flags
   end interface

   public :: update_flags
   private :: update_lo_flags[%
   @end @if %][%
@else %][%
   @if use_flags_1 %]

   interface update_flags
      module procedure update_virt_flags
   end interface

   public :: update_flags
   private :: update_virt_flags[%
   @end @if %][%
@end @if %][%
@if extension ninja %]
   public :: ninja_exit[%
@end @if %]
contains[%

@if use_flags_0 %]
!---#[ subroutine update_lo_flags:
subroutine     update_lo_flags(flags)
   implicit none
   type(lo_flags), intent(in) :: flags[%
   @for repeat min_diagram_0 max_diagram_0 inclusive=.true. var=DIAG%][%
      @for elements lo_flags diagram=DIAG delimiter=\ %][%
         @if is_first %]
   evaluate_lo_diagram([%DIAG%]) = [%
         @else %].or.[%
         @end @if %]flags%eval[% $_ assuffix=\_ %][%
      @end @for %][%
   @end @for range %]
end subroutine update_lo_flags
!---#] subroutine update_lo_flags:[%
@end @if use_flags_0 %][%

@if use_flags_1 %]
!---#[ subroutine update_virt_flags:
subroutine     update_virt_flags(flags)
   implicit none
   type(virt_flags), intent(in) :: flags[%
   @for groups var=grp %]
   !---#[ group [%grp%]:[%

      @for elements nlo_flags group=grp delimiter=\  %][%
         @if is_first %]
   evaluate_virt_group([%grp%]) = [%
         @else %].or.[%
         @end @if %]flags%eval[% $_ assuffix=\_%][%
      @end @for %][%


      @for diagrams group=grp var=DIAG idxshift=1 %][%
         @for elements flags delimiter=\  %][%
            @if is_first %]
   evaluate_virt_diagram([%DIAG%]) = [%
            @else %].or.[%
            @end @if %]flags%eval[% $_ assuffix=\_%][%
         @end @for %][%
      @end @for diagrams %]
   !---#] group [%grp%]:[%
   @end @for groups%]
end subroutine update_virt_flags
!---#] subroutine update_lo_flags:[%
@end @if use_flags_1 %][%

   @if extension ninja %]
!---#[ subroutine ninja_exit:
subroutine ninja_exit()
  use ninjago_module, only: ninja_clear_integral_cache
  implicit none
  !------#[ call ninja_clear_integral_cache():
  call ninja_clear_integral_cache()
  !------#] call ninja_clear_integral_cache():
end subroutine ninja_exit
!---#] subroutine ninja_exit:[%
   @end @if extension ninja %]
end module [% process_name asprefix=\_ %]groups
