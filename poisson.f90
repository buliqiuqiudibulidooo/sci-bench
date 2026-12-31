program poisson
  use iso_fortran_env, only: dp => real64
  use omp_lib
  implicit none
  integer :: n, i, j, k, colour, sweeps, threads, unit
  real(dp), allocatable :: u(:,:), rhs(:,:)
  real(dp) :: pi, omega, t0, elapsed, target
  character(32) :: arg, mode

  call get_command_argument(1, arg)
  read(arg, *) n
  call get_command_argument(2, mode)
  if (n < 16 .or. n > 512) error stop 'invalid grid'
  if (mode /= 'full' .and. mode /= 'early') error stop 'invalid mode'
  allocate(u(0:n,0:n), rhs(1:n-1,1:n-1))
  u = 0.0_dp
  pi = acos(-1.0_dp)
  omega = 2.0_dp / (1.0_dp + sin(pi/n))
  do j = 1, n-1
    do i = 1, n-1
      rhs(i,j) = 2*(pi/n)**2 * sin(pi*i/n) * sin(pi*j/n)
    end do
  end do
  sweeps = 6*n
  ! Negative control simulates a premature stopping bug.
  if (mode == 'early') sweeps = n/2
  t0 = omp_get_wtime()
  !$omp parallel default(none) shared(u,rhs,n,omega,threads,sweeps) private(i,j,k,colour,target)
  !$omp single
  threads = omp_get_num_threads()
  !$omp end single
  do k = 1, sweeps
    do colour = 0, 1
      !$omp do schedule(static)
      do j = 1, n-1
        do i = 1+mod(j+colour+1,2), n-1, 2
          target = 0.25_dp*(u(i-1,j)+u(i+1,j)+u(i,j-1)+u(i,j+1)+rhs(i,j))
          u(i,j) = u(i,j) + omega*(target-u(i,j))
        end do
      end do
      !$omp end do
      ! The implicit barrier makes the next colour safe to read.
    end do
  end do
  !$omp end parallel
  elapsed = omp_get_wtime() - t0
  open(newunit=unit,file='field.bin',access='stream',form='unformatted',status='replace')
  write(unit) u
  close(unit)
  print *, 'rb-sor-v1', n, sweeps, threads, elapsed
end program
