#define _GNU_SOURCE
#include <arpa/inet.h>
#include <endian.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <unistd.h>
struct stream {
  int fd;
  size_t used;
  unsigned char buf[32];
};
static uint64_t read64(unsigned char *p) {
  uint64_t x;
  memcpy(&x, p, 8);
  return be64toh(x);
}
static int parse(unsigned char *p) {
  uint32_t symbol;
  memcpy(&symbol, p + 4, 4);
  symbol = ntohl(symbol);
  uint64_t seq = read64(p + 8), ts = read64(p + 16), price = read64(p + 24);
  if (p[0] != 1 || p[1] != 1 || p[2] || p[3] != 32 || !symbol || symbol > 6 ||
      !seq || !ts || !price || price > 100000000)
    return -1;
  printf("%u %lu %lu %lu\n", symbol, seq, ts, price);
  fflush(stdout);
  return 0;
}
int main(int argc, char **argv) {
  int server = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0),
      ep = epoll_create1(0), one = 1;
  setsockopt(server, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
  struct sockaddr_in addr = {.sin_family = AF_INET,
                             .sin_addr.s_addr = htonl(INADDR_LOOPBACK),
                             .sin_port =
                                 htons(argc > 1 ? atoi(argv[1]) : 9941)};
  struct epoll_event ev = {.events = EPOLLIN}, events[32];
  if (bind(server, (void *)&addr, sizeof addr) || listen(server, 16) ||
      epoll_ctl(ep, EPOLL_CTL_ADD, server, &ev)) {
    perror("feed");
    return 1;
  }
  int clients = 0;
  for (;;) {
    int n = epoll_wait(ep, events, 32, -1);
    if (n < 0) {
      if (errno == EINTR)
        continue;
      return 1;
    }
    for (int i = 0; i < n; i++) {
      struct stream *s = events[i].data.ptr;
      if (!s) {
        int fd = accept4(server, NULL, NULL, SOCK_NONBLOCK);
        if (fd < 0)
          continue;
        if (clients >= 16 || !(s = calloc(1, sizeof *s))) {
          close(fd);
          continue;
        }
        s->fd = fd;
        ev.data.ptr = s;
        if (epoll_ctl(ep, EPOLL_CTL_ADD, fd, &ev)) {
          free(s);
          close(fd);
          continue;
        }
        clients++;
        continue;
      }
      ssize_t got = read(s->fd, s->buf + s->used, sizeof s->buf - s->used);
      if (got < 0 && (errno == EAGAIN || errno == EINTR))
        continue;
      if (got > 0) {
        s->used += got;
        if (s->used < 32)
          continue;
        s->used = 0;
        if (!parse(s->buf))
          continue;
      }
      close(s->fd);
      free(s);
      clients--;
    }
  }
}
